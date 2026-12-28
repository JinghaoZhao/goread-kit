#!/usr/bin/env python3
"""Zero-dependency offline verifier and open Markdown/OPML unpacker for GoRead .goreadbackup archives.

Aligns directly with GoRead's `LibraryBackupArchive` and `LibraryBackupPayload` schema:
- Verifies `format == "GoReadLibrary"`, `version == 1`, and the outer `sha256` digest over raw `payload` bytes.
- Verifies each cached `BackupTranslation` entry's deterministic SHA-256 ID (`SHA256("{originalText}-{language}")`).
- Decodes Swift `JSONEncoder` Apple Reference Date timestamps (`2001-01-01T00:00:00Z` + seconds) or ISO-8601 dates.
- Defaults to privacy-safe aggregate `--stats` output (counts and `readingMode` distribution only, zero raw URLs or titles).
- Unpacks saved articles (with persisted `readingMode`, `lastReadPosition`, summaries, and bilingual highlights) to portable Markdown (`--markdown-out`) and saved feed subscriptions to standard OPML 2.0 (`--opml-out`).
"""

from __future__ import annotations

import argparse
import base64
import binascii
import datetime
import hashlib
import html
import json
from pathlib import Path
import re
import sys
from typing import Any


APPLE_REFERENCE_EPOCH_OFFSET = 978307200.0  # 2001-01-01T00:00:00Z in Unix epoch seconds
MAX_BACKUP_BYTES = 100 * 1024 * 1024


class BackupValidationError(ValueError):
    """Raised when a GoRead backup envelope or payload fails integrity verification."""


def apple_date_to_iso(value: Any) -> str | None:
    """Convert Swift JSONEncoder Date (seconds since 2001-01-01 UTC) or ISO string to UTC ISO-8601."""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        unix_ts = float(value) + APPLE_REFERENCE_EPOCH_OFFSET
        dt = datetime.datetime.fromtimestamp(unix_ts, tz=datetime.timezone.utc)
        return dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    if isinstance(value, str):
        s = value.strip()
        return s or None
    return None


def compute_translation_id(original_text: str, language: str) -> str:
    """Reproduce `TranslatedParagraph.generateID(for:language:)` (`SHA256("{text}-{language}")`)."""
    combined = f"{original_text}-{language}".encode("utf-8")
    return hashlib.sha256(combined).hexdigest()


def _strip_html_to_prose(raw_html: str) -> str:
    if not raw_html:
        return ""
    cleaned = re.sub(r"(?is)<(script|style)\b[^>]*>.*?</\1>", "", raw_html)
    cleaned = re.sub(r"(?i)<\s*br\s*/?\s*>", "\n", cleaned)
    cleaned = re.sub(r"(?i)</\s*(p|div|h[1-6]|li|blockquote|section|article)\s*>", "\n\n", cleaned)
    cleaned = re.sub(r"<[^>]+>", "", cleaned)
    cleaned = html.unescape(cleaned)
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in cleaned.splitlines()]
    out_paragraphs: list[str] = []
    cur: list[str] = []
    for ln in lines:
        if not ln:
            if cur:
                out_paragraphs.append(" ".join(cur))
                cur = []
        else:
            cur.append(ln)
    if cur:
        out_paragraphs.append(" ".join(cur))
    return "\n\n".join(out_paragraphs)


def _xml_escape(value: str) -> str:
    return (
        (value or "")
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def load_and_verify_backup(input_path: str | Path) -> dict[str, Any]:
    """Load either a `.goreadbackup` package folder or a `library.json` file and verify SHA-256."""
    path = Path(input_path)
    resource_files: list[dict[str, Any]] = []
    if path.is_dir():
        meta_path = path / "library.json"
        res_dir = path / "resources"
        if not meta_path.is_file():
            raise BackupValidationError(f"Missing library.json inside backup directory: {path.name}")
        if res_dir.is_dir():
            for child in sorted(res_dir.iterdir()):
                if child.is_file() and not child.is_symlink():
                    data = child.read_bytes()
                    resource_files.append(
                        {
                            "file_name": child.name,
                            "byte_count": len(data),
                            "sha256": hashlib.sha256(data).hexdigest(),
                        }
                    )
    elif path.is_file():
        meta_path = path
    else:
        raise BackupValidationError(f"Backup path does not exist: {path}")

    raw_envelope_bytes = meta_path.read_bytes()
    if len(raw_envelope_bytes) > MAX_BACKUP_BYTES:
        raise BackupValidationError("Backup file exceeds 100 MB supported limit.")

    return parse_and_verify_envelope_bytes(raw_envelope_bytes, resource_files=resource_files)


def parse_and_verify_envelope_bytes(
    raw_envelope_bytes: bytes,
    resource_files: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Verify `LibraryBackupArchive` envelope bytes and return decoded payload + audit report."""
    try:
        envelope = json.loads(raw_envelope_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise BackupValidationError(f"Invalid UTF-8 JSON envelope: {exc}") from exc

    if not isinstance(envelope, dict):
        raise BackupValidationError("Backup envelope must be a JSON object.")

    fmt = envelope.get("format")
    if fmt != "GoReadLibrary":
        raise BackupValidationError(f"Unsupported backup format: {fmt!r} (expected 'GoReadLibrary').")

    version = envelope.get("version")
    if version != 1:
        raise BackupValidationError(f"Unsupported backup version: {version!r} (expected 1).")

    b64_payload = envelope.get("payload")
    expected_sha256 = str(envelope.get("sha256") or "").strip().lower()
    if not isinstance(b64_payload, str) or not expected_sha256:
        raise BackupValidationError("Envelope missing base64 'payload' or 'sha256' checksum.")

    try:
        payload_bytes = base64.b64decode(b64_payload, validate=True)
    except binascii.Error as exc:
        raise BackupValidationError(f"Invalid base64 payload encoding: {exc}") from exc

    actual_sha256 = hashlib.sha256(payload_bytes).hexdigest()
    if actual_sha256 != expected_sha256:
        raise BackupValidationError(
            f"Payload SHA-256 mismatch: expected {expected_sha256}, computed {actual_sha256}."
        )

    try:
        payload = json.loads(payload_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise BackupValidationError(f"Decoded payload is not valid UTF-8 JSON: {exc}") from exc

    if not isinstance(payload, dict):
        raise BackupValidationError("Decoded backup payload must be a JSON object.")

    articles = payload.get("articles") or []
    collections = payload.get("collections") or []
    translations = payload.get("translations") or []
    states = payload.get("states") or []
    annotations = payload.get("annotations") or []
    summaries = payload.get("summaries") or []
    feeds = payload.get("feeds") or []
    qa_threads = payload.get("qaThreads") or []
    inline_resources = payload.get("resources") or []

    if not all(
        isinstance(x, list)
        for x in (
            articles,
            collections,
            translations,
            states,
            annotations,
            summaries,
            feeds,
            qa_threads,
            inline_resources,
        )
    ):
        raise BackupValidationError("Malformed backup collections in payload.")

    valid_translation_hashes = 0
    invalid_translation_hashes = 0
    for tr in translations:
        if not isinstance(tr, dict):
            raise BackupValidationError("Translation record must be an object.")
        orig = str(tr.get("originalText") or "")
        lang = str(tr.get("language") or "")
        tid = str(tr.get("id") or "").lower()
        if lang and tid == compute_translation_id(orig, lang):
            valid_translation_hashes += 1
        else:
            invalid_translation_hashes += 1

    if invalid_translation_hashes > 0:
        raise BackupValidationError(
            f"{invalid_translation_hashes} cached paragraph translation(s) failed SHA-256 key verification."
        )

    mode_counts = {"original": 0, "bilingual": 0, "translated": 0}
    unread_count = 0
    read_count = 0
    downloaded_count = 0
    for art in articles:
        if not isinstance(art, dict):
            raise BackupValidationError("Article record must be an object.")
        mode = str(art.get("readingMode") or "original")
        if mode not in mode_counts:
            raise BackupValidationError(f"Invalid article readingMode: {mode!r}")
        mode_counts[mode] += 1
        if art.get("isRead"):
            read_count += 1
        else:
            unread_count += 1
        if art.get("isDownloaded"):
            downloaded_count += 1

    res_list = resource_files or []
    summary_stats = {
        "tool": "goread_backup_cli",
        "envelope_verified": True,
        "format": fmt,
        "version": version,
        "payload_sha256": actual_sha256,
        "payload_byte_count": len(payload_bytes),
        "created_at_utc": apple_date_to_iso(payload.get("createdAt")),
        "total_articles": len(articles),
        "unread_articles": unread_count,
        "read_articles": read_count,
        "offline_downloaded_articles": downloaded_count,
        "reading_mode_counts": mode_counts,
        "collections_count": len(collections),
        "cached_paragraph_translations_count": len(translations),
        "verified_translation_sha256_keys": valid_translation_hashes,
        "annotations_count": len(annotations),
        "summaries_count": len(summaries),
        "feeds_count": len(feeds),
        "qa_threads_count": len(qa_threads),
        "inline_resource_attachments_count": len(inline_resources),
        "package_resource_files_count": len(res_list),
        "credentials_exported": False,
    }
    return {
        "stats": summary_stats,
        "payload": payload,
    }


def render_unpacked_markdown(payload: dict[str, Any]) -> str:
    """Render all saved articles, persisted readingMode, summaries, and highlights to portable Markdown."""
    articles = payload.get("articles") or []
    collections = {
        str(c.get("id")): str(c.get("name") or "")
        for c in (payload.get("collections") or [])
        if isinstance(c, dict) and c.get("id")
    }
    annotations_by_article: dict[str, list[dict[str, Any]]] = {}
    for ann in payload.get("annotations") or []:
        if isinstance(ann, dict) and ann.get("articleID"):
            aid = str(ann["articleID"])
            annotations_by_article.setdefault(aid, []).append(ann)
    for aid in annotations_by_article:
        annotations_by_article[aid].sort(key=lambda a: int(a.get("blockOrderIndex") or 0))

    summaries_by_article: dict[str, list[dict[str, Any]]] = {}
    for sm in payload.get("summaries") or []:
        if isinstance(sm, dict) and sm.get("articleID"):
            summaries_by_article.setdefault(str(sm["articleID"]), []).append(sm)

    created_iso = apple_date_to_iso(payload.get("createdAt")) or "unknown"
    lines: list[str] = [
        "# GoRead Unpacked Library Archive",
        "",
        f"- Backup created (UTC): `{created_iso}`",
        f"- Articles unpacked: `{len(articles)}`",
        "",
    ]

    for idx, art in enumerate(articles, start=1):
        aid = str(art.get("id") or "")
        title = str(art.get("title") or "Untitled Article").strip()
        url = str(art.get("url") or "").strip()
        domain = str(art.get("domain") or "").strip()
        mode = str(art.get("readingMode") or "original")
        is_read = bool(art.get("isRead"))
        scroll = float(art.get("lastReadPosition") or 0.0)
        saved_iso = apple_date_to_iso(art.get("savedAt")) or "unknown"
        col_names = [
            collections[str(cid)]
            for cid in (art.get("collectionIDs") or [])
            if str(cid) in collections and collections[str(cid)]
        ]

        lines.append("---")
        lines.append("")
        lines.append(f"## {idx}. {title}")
        lines.append("")
        if url:
            lines.append(f"- Source: <{url}>")
        if domain:
            lines.append(f"- Domain: `{domain}`")
        lines.append(f"- Saved (UTC): `{saved_iso}`")
        lines.append(
            f"- Persisted state: `readingMode={mode}` · `status={'read' if is_read else 'unread'}` · `scroll={scroll:.2f}`"
        )
        if col_names:
            lines.append(f"- Collections: {', '.join(col_names)}")
        lines.append("")

        for sm in summaries_by_article.get(aid, []):
            headline = str(sm.get("headline") or "").strip()
            if headline:
                lines.append(f"### Summary ({sm.get('language', 'auto')})")
                lines.append("")
                lines.append(headline)
                for tk in sm.get("takeaways") or []:
                    if str(tk).strip():
                        lines.append(f"- {str(tk).strip()}")
                lines.append("")

        prose = _strip_html_to_prose(str(art.get("originalContent") or ""))
        if prose:
            lines.append("### Saved Original Prose")
            lines.append("")
            lines.append(prose)
            lines.append("")

        anns = annotations_by_article.get(aid, [])
        if anns:
            lines.append("### Highlights & Notes")
            lines.append("")
            for ann in anns:
                orig = str(ann.get("originalExcerpt") or "").strip()
                trans = str(ann.get("translatedExcerpt") or "").strip()
                note = str(ann.get("note") or "").strip()
                if orig:
                    for ln in orig.splitlines():
                        lines.append(f"> {ln}")
                    if trans and trans != orig:
                        lines.append(">")
                        for ln in trans.splitlines():
                            lines.append(f"> {ln}")
                    lines.append("")
                if note:
                    lines.append(f"- **Note:** {note}")
                    lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def render_feeds_opml(payload: dict[str, Any]) -> str:
    """Export `FeedSubscription` records from a GoRead backup payload to standard OPML 2.0."""
    feeds = payload.get("feeds") or []
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<opml version="2.0">',
        "  <head><title>GoRead Backup Subscriptions</title></head>",
        "  <body>",
    ]
    for fd in feeds:
        if not isinstance(fd, dict):
            continue
        feed_url = str(fd.get("feedURL") or "").strip()
        if not feed_url:
            continue
        title = _xml_escape(str(fd.get("title") or feed_url).strip())
        site_url = str(fd.get("siteURL") or "").strip()
        html_attr = f' htmlUrl="{_xml_escape(site_url)}"' if site_url else ""
        lines.append(
            f'    <outline type="rss" text="{title}" title="{title}" xmlUrl="{_xml_escape(feed_url)}"{html_attr}/>'
        )
    lines.extend(["  </body>", "</opml>"])
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="goread-backup",
        description=(
            "Offline SHA-256 verifier and zero-lock-in Markdown/OPML unpacker for "
            "GoRead .goreadbackup directories and library.json archives."
        ),
    )
    parser.add_argument(
        "backup_path",
        help="Path to a .goreadbackup directory or library.json archive file.",
    )
    parser.add_argument(
        "--stats",
        action="store_true",
        help="Print privacy-safe JSON summary counts only (default when no output files are specified).",
    )
    parser.add_argument(
        "--show-articles",
        action="store_true",
        help="Include per-article title, domain, persisted readingMode, and scroll position in JSON output.",
    )
    parser.add_argument(
        "--markdown-out",
        metavar="PATH",
        help="Write unpacked articles, persisted reading modes, summaries, and bilingual highlights to a Markdown file.",
    )
    parser.add_argument(
        "--opml-out",
        metavar="PATH",
        help="Write saved RSS/Atom/JSON Feed subscriptions from the backup to an OPML 2.0 file.",
    )
    args = parser.parse_args(argv)

    try:
        verified = load_and_verify_backup(args.backup_path)
    except BackupValidationError as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False, indent=2), file=sys.stderr)
        return 1

    payload = verified["payload"]
    report = dict(verified["stats"])

    if args.show_articles:
        report["articles"] = [
            {
                "title": art.get("title"),
                "domain": art.get("domain"),
                "url": art.get("url"),
                "readingMode": art.get("readingMode"),
                "isRead": bool(art.get("isRead")),
                "lastReadPosition": art.get("lastReadPosition"),
                "savedAtUtc": apple_date_to_iso(art.get("savedAt")),
            }
            for art in (payload.get("articles") or [])
        ]

    if args.markdown_out:
        md_path = Path(args.markdown_out)
        md_path.write_text(render_unpacked_markdown(payload), encoding="utf-8")
        report["markdown_written"] = str(md_path)

    if args.opml_out:
        opml_path = Path(args.opml_out)
        opml_path.write_text(render_feeds_opml(payload), encoding="utf-8")
        report["opml_written"] = str(opml_path)

    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
