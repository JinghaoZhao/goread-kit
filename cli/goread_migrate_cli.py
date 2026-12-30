#!/usr/bin/env python3
"""Zero-dependency local migration helper for GoRead (iOS / iPadOS).

Parses local exports from Instapaper CSV, Readwise Reader CSV, legacy Pocket CSV
or ril_export.html archives, Omnivore metadata_*.json (or Omnivore .zip export
bundles), GoodLinks JSON, Wallabag v2 JSON, Apple Safari Bookmarks.plist
(binary or XML plist, isolating com.apple.ReadingList unread items),
Raindrop.io CSV, and Netscape Bookmarks HTML (Safari / Chrome),
normalizes URLs using the exact same rules as GoRead's URLValidation.swift, and
emits:
  1) A small, deduplicated batch of candidate HTTP(S) article URLs (default
     --limit 10; excluding Archive/Read rows while keeping Unread, custom
     folders, or untagged rows, preferring newer timestamps when present and
     preserving original order otherwise) for GoRead's `SaveLinkToGoReadIntent`
     Apple Shortcut; and
  2) An optional OPML 2.0 file matching GoRead's `OPMLCodec.swift` schema for
     candidate inferred newsletter/blog feeds (e.g. Substack & Medium authors).

Default `--stats` prints aggregate counts only (no raw URLs) for privacy hygiene.
Uses only Python 3 standard library. Makes zero network calls.
"""

from __future__ import annotations

import argparse
import csv
import datetime
import html.parser
import json
import os
import plistlib
import re
import sys
import urllib.parse
import zipfile
from dataclasses import dataclass

# Mirrors GoReadShared/Services/URLValidation.swift lines 13-36
TRACKING_QUERY_PARAMETERS: frozenset[str] = frozenset(
    {
        "utm_source",
        "utm_medium",
        "utm_campaign",
        "utm_term",
        "utm_content",
        "utm_id",
        "utm_reader",
        "utm_name",
        "fbclid",
        "gclid",
        "dclid",
        "msclkid",
        "igshid",
        "mc_cid",
        "mc_eid",
        "spm",
        "_hsenc",
        "_hsmi",
        "mkt_tok",
        "yclid",
        "ref_src",
        "ref_url",
    }
)

RESERVED_SUBSTACK_HOSTS: frozenset[str] = frozenset(
    {"substack", "www", "open", "api", "cdn", "substackcdn", "support", "on"}
)


@dataclass
class SavedEntry:
    url: str
    title: str
    is_archived: bool
    timestamp: int
    order_index: int


@dataclass
class CandidateFeed:
    title: str
    feed_url: str
    site_url: str
    saved_article_count: int


def canonicalize_web_url(raw: str) -> str | None:
    """Mirror GoRead's URLValidation.canonicalizedWebURL(from:)."""
    trimmed = (raw or "").strip()
    if not trimmed:
        return None
    try:
        split = urllib.parse.urlsplit(trimmed)
    except ValueError:
        return None

    scheme = split.scheme.lower()
    if scheme not in ("http", "https"):
        return None

    try:
        port = split.port
    except ValueError:
        return None

    hostname = split.hostname
    if not hostname:
        return None
    lower_host = hostname.lower()
    # Bracket IPv6 literals if present
    if ":" in lower_host and not lower_host.startswith("["):
        netloc = f"[{lower_host}]"
    else:
        netloc = lower_host

    if port is not None and not (
        (scheme == "http" and port == 80) or (scheme == "https" and port == 443)
    ):
        netloc = f"{netloc}:{port}"

    if split.username is not None:
        userinfo = split.username
        if split.password is not None:
            userinfo = f"{userinfo}:{split.password}"
        netloc = f"{userinfo}@{netloc}"

    query = ""
    if split.query:
        kept_raw_items: list[str] = []
        for raw_item in split.query.split("&"):
            if not raw_item:
                continue
            raw_name, sep, _ = raw_item.partition("=")
            if not raw_name and not sep:
                continue
            decoded_name = urllib.parse.unquote(raw_name)
            if not decoded_name:
                continue
            if decoded_name.lower() in TRACKING_QUERY_PARAMETERS:
                continue
            kept_raw_items.append(raw_item)
        if kept_raw_items:
            query = "&".join(kept_raw_items)

    fragment = split.fragment
    if fragment and not (fragment.startswith("/") or fragment.startswith("!")):
        fragment = ""

    return urllib.parse.urlunsplit((scheme, netloc, split.path, query, fragment))


def xml_escape(value: str) -> str:
    """Mirror OPMLCodec.swift xmlEscape (& < > " ')."""
    return (
        value.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
        .replace("'", "&apos;")
    )


def _parse_timestamp(raw: str | int | float | datetime.datetime | None) -> int:
    if raw is None or isinstance(raw, bool):
        return 0
    if isinstance(raw, datetime.datetime):
        dt = raw if raw.tzinfo is not None else raw.replace(tzinfo=datetime.timezone.utc)
        return max(0, int(dt.timestamp()))
    if isinstance(raw, (int, float)):
        return max(0, int(raw)) if raw > 0 else 0
    s = str(raw).strip()
    if not s:
        return 0
    if re.fullmatch(r"\d+(?:\.\d+)?", s):
        val = int(float(s))
        return val if val > 0 else 0
    norm_iso = re.sub(r"([+-]\d{2})(\d{2})$", r"\1:\2", s.replace("Z", "+00:00"))
    try:
        dt = datetime.datetime.fromisoformat(norm_iso)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=datetime.timezone.utc)
        return max(0, int(dt.timestamp()))
    except ValueError:
        return 0


class _BookmarkAndPocketHTMLParser(html.parser.HTMLParser):
    def __init__(self, is_pocket_export: bool) -> None:
        super().__init__()
        self.is_pocket_export = is_pocket_export
        self.entries: list[SavedEntry] = []
        self.skipped_non_http_count: int = 0
        self._in_h1 = False
        self._h1_buf: list[str] = []
        self._current_section = "unread"
        self._active_href: str | None = None
        self._active_ts: int = 0
        self._a_buf: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        lower = tag.lower()
        if lower == "h1":
            self._in_h1 = True
            self._h1_buf = []
        elif lower == "a":
            attr_map = {k.lower(): (v or "") for k, v in attrs}
            href = attr_map.get("href", "").strip()
            if href:
                self._active_href = href
                self._active_ts = _parse_timestamp(
                    attr_map.get("time_added") or attr_map.get("add_date")
                )
                self._a_buf = []

    def handle_data(self, data: str) -> None:
        if self._in_h1:
            self._h1_buf.append(data)
        if self._active_href is not None:
            self._a_buf.append(data)

    def handle_endtag(self, tag: str) -> None:
        lower = tag.lower()
        if lower == "h1" and self._in_h1:
            self._in_h1 = False
            heading = "".join(self._h1_buf).strip().lower()
            if self.is_pocket_export:
                if "archive" in heading:
                    self._current_section = "archive"
                elif "unread" in heading:
                    self._current_section = "unread"
        elif lower == "a" and self._active_href is not None:
            raw_url = self._active_href
            title = re.sub(r"\s+", " ", "".join(self._a_buf)).strip()
            self._active_href = None
            canon = canonicalize_web_url(raw_url)
            if canon:
                archived = self.is_pocket_export and (self._current_section == "archive")
                self.entries.append(
                    SavedEntry(
                        url=canon,
                        title=title or urllib.parse.urlsplit(canon).hostname or canon,
                        is_archived=archived,
                        timestamp=self._active_ts,
                        order_index=len(self.entries),
                    )
                )
            elif raw_url:
                self.skipped_non_http_count += 1


def detect_format(text: str, explicit_format: str = "auto") -> str:
    if explicit_format != "auto":
        return explicit_format
    head = text[:4096].lstrip()
    lower_head = head.lower()
    if "<plist" in lower_head or "<!doctype plist" in lower_head:
        return "safari_reading_list_plist"
    if head.startswith("[") or head.startswith("{"):
        try:
            parsed = json.loads(text)
            if isinstance(parsed, dict) and parsed.get("_goread_plist_kind") == "safari_reading_list":
                return "safari_reading_list_plist"
            if isinstance(parsed, list):
                items = parsed
            elif isinstance(parsed, dict):
                for key in ("items", "links", "entries"):
                    if isinstance(parsed.get(key), list):
                        items = parsed[key]
                        break
                else:
                    items = None
            else:
                items = None
            if isinstance(items, list):
                if not items:
                    if isinstance(parsed, dict) and "links" in parsed:
                        return "goodlinks_json"
                    if isinstance(parsed, dict) and "entries" in parsed:
                        return "wallabag_json"
                    return "omnivore_json"
                first = items[0]
                if isinstance(first, dict):
                    if any(k in first for k in ("readAt", "addedAt")):
                        return "goodlinks_json"
                    if any(k in first for k in ("is_archived", "http_status", "domain_name")) or (
                        "created_at" in first and "is_starred" in first
                    ):
                        return "wallabag_json"
                    if any(
                        k in first for k in ("savedAt", "originalArticleUrl", "slug", "state", "url")
                    ):
                        return "omnivore_json"
        except ValueError:
            pass
    if "<html" in lower_head or "<!doctype" in lower_head or "<a " in lower_head:
        if "ril_export" in lower_head or "<h1>unread</h1>" in lower_head or "time_added=" in lower_head:
            return "pocket_html"
        return "bookmarks_html"

    first_line = head.splitlines()[0] if head.splitlines() else ""
    cols = {c.strip().strip('"').lower() for c in first_line.split(",")}
    if "time_added" in cols and "status" in cols:
        return "pocket_csv"
    if "folder" in cols and "selection" in cols:
        return "instapaper_csv"
    if "location" in cols or "source url" in cols or "source_url" in cols or "readwise url" in cols:
        return "readwise_csv"
    if "url" in cols and ("created" in cols or "highlights" in cols or "favorite" in cols or "excerpt" in cols):
        return "raindrop_csv"
    if "url" in cols:
        return "instapaper_csv"
    raise ValueError("Unable to auto-detect export format; pass --format explicitly.")


def _parse_omnivore_items(items: list[dict], start_order: int = 0) -> tuple[list[SavedEntry], int]:
    entries: list[SavedEntry] = []
    skipped_non_http = 0
    for offset, item in enumerate(items):
        if not isinstance(item, dict):
            continue
        orig_cand = str(item.get("originalArticleUrl") or "").strip()
        url_cand = str(item.get("url") or "").strip()
        had_raw = bool(orig_cand or url_cand)
        chosen = ""
        for cand in (orig_cand, url_cand):
            canon_cand = canonicalize_web_url(cand)
            if canon_cand:
                host = (urllib.parse.urlsplit(canon_cand).hostname or "").lower()
                if not (host == "omnivore.app" or host.endswith(".omnivore.app")):
                    chosen = canon_cand
                    break
        if not chosen:
            if had_raw:
                skipped_non_http += 1
            continue
        state = str(item.get("state") or "Active").strip().lower()
        raw_labels = item.get("labels") or []
        label_names: set[str] = set()
        if isinstance(raw_labels, list):
            for lb in raw_labels:
                if isinstance(lb, dict):
                    label_names.add(str(lb.get("name") or "").strip().lower())
                else:
                    label_names.add(str(lb).strip().lower())
        is_archived = (
            state in ("archived", "archive", "deleted")
            or "archived" in label_names
            or "archive" in label_names
            or bool(item.get("archivedAt"))
        )
        ts = _parse_timestamp(
            str(item.get("savedAt") or item.get("createdAt") or item.get("publishedAt") or "")
        )
        title = str(item.get("title") or "").strip() or urllib.parse.urlsplit(chosen).hostname or chosen
        entries.append(
            SavedEntry(
                url=chosen,
                title=title,
                is_archived=is_archived,
                timestamp=ts,
                order_index=start_order + offset,
            )
        )
    return entries, skipped_non_http


def _parse_goodlinks_items(items: list[dict], start_order: int = 0) -> tuple[list[SavedEntry], int]:
    entries: list[SavedEntry] = []
    skipped_non_http = 0
    for offset, item in enumerate(items):
        if not isinstance(item, dict):
            continue
        raw_url = str(item.get("url") or "").strip()
        canon = canonicalize_web_url(raw_url)
        if not canon:
            if raw_url:
                skipped_non_http += 1
            continue
        read_at_raw = item.get("readAt")
        read_ts = _parse_timestamp(read_at_raw)
        is_archived = bool(read_ts > 0) or bool(item.get("archived"))
        ts = _parse_timestamp(item.get("addedAt") or item.get("createdAt"))
        title = str(item.get("title") or "").strip() or urllib.parse.urlsplit(canon).hostname or canon
        entries.append(
            SavedEntry(
                url=canon,
                title=title,
                is_archived=is_archived,
                timestamp=ts,
                order_index=start_order + offset,
            )
        )
    return entries, skipped_non_http


def _parse_wallabag_items(items: list[dict], start_order: int = 0) -> tuple[list[SavedEntry], int]:
    entries: list[SavedEntry] = []
    skipped_non_http = 0
    for offset, item in enumerate(items):
        if not isinstance(item, dict):
            continue
        raw_url = str(item.get("given_url") or item.get("url") or "").strip()
        canon = canonicalize_web_url(raw_url)
        if not canon:
            if raw_url:
                skipped_non_http += 1
            continue
        arch_val = item.get("is_archived")
        is_archived = arch_val in (1, True, "1", "true", "True")
        ts = _parse_timestamp(item.get("created_at") or item.get("updated_at"))
        title = str(item.get("title") or "").strip() or urllib.parse.urlsplit(canon).hostname or canon
        entries.append(
            SavedEntry(
                url=canon,
                title=title,
                is_archived=is_archived,
                timestamp=ts,
                order_index=start_order + offset,
            )
        )
    return entries, skipped_non_http


def _extract_safari_reading_list_records(plist_root: object) -> list[dict]:
    """Extract normalized records from a parsed Safari Bookmarks.plist tree."""
    if not isinstance(plist_root, dict):
        return []

    def _find_reading_list_node(node: object) -> dict | None:
        if not isinstance(node, dict):
            return None
        if node.get("Title") == "com.apple.ReadingList" and isinstance(node.get("Children"), list):
            return node
        for child in node.get("Children") or []:
            found = _find_reading_list_node(child)
            if found is not None:
                return found
        return None

    rl_node = _find_reading_list_node(plist_root)
    records: list[dict] = []

    def _collect_leaves(node: object, inside_reading_list: bool) -> None:
        if not isinstance(node, dict):
            return
        btype = node.get("WebBookmarkType")
        if btype == "WebBookmarkTypeLeaf" or "URLString" in node:
            raw_url = str(node.get("URLString") or "").strip()
            uri_dict = node.get("URIDictionary") if isinstance(node.get("URIDictionary"), dict) else {}
            non_sync = (
                node.get("ReadingListNonSync")
                if isinstance(node.get("ReadingListNonSync"), dict)
                else {}
            )
            rl_meta = node.get("ReadingList") if isinstance(node.get("ReadingList"), dict) else {}
            title = (
                str(uri_dict.get("title") or non_sync.get("Title") or node.get("Title") or "").strip()
            )
            added_ts = _parse_timestamp(rl_meta.get("DateAdded"))
            viewed_raw = rl_meta.get("DateLastViewed")
            is_viewed = bool(inside_reading_list and viewed_raw is not None and _parse_timestamp(viewed_raw) > 0)
            records.append(
                {
                    "url": raw_url,
                    "title": title,
                    "timestamp": added_ts,
                    "is_archived": is_viewed,
                }
            )
            return
        for child in node.get("Children") or []:
            _collect_leaves(child, inside_reading_list)

    if rl_node is not None:
        _collect_leaves(rl_node, inside_reading_list=True)
    else:
        _collect_leaves(plist_root, inside_reading_list=False)
    return records


def _parse_safari_plist_entries(text: str) -> tuple[list[SavedEntry], int]:
    stripped = text.lstrip()
    if stripped.startswith("{"):
        wrapper = json.loads(stripped)
        records = wrapper.get("items") or []
    else:
        plist_root = plistlib.loads(text.encode("utf-8"))
        records = _extract_safari_reading_list_records(plist_root)

    entries: list[SavedEntry] = []
    skipped_non_http = 0
    for idx, rec in enumerate(records):
        if not isinstance(rec, dict):
            continue
        raw_url = str(rec.get("url") or "").strip()
        canon = canonicalize_web_url(raw_url)
        if not canon:
            if raw_url:
                skipped_non_http += 1
            continue
        title = str(rec.get("title") or "").strip() or urllib.parse.urlsplit(canon).hostname or canon
        entries.append(
            SavedEntry(
                url=canon,
                title=title,
                is_archived=bool(rec.get("is_archived")),
                timestamp=_parse_timestamp(rec.get("timestamp")),
                order_index=idx,
            )
        )
    return entries, skipped_non_http


def load_export_text(path: str) -> tuple[str, str | None]:
    """Load plain text export, binary/XML Safari Bookmarks.plist, or Omnivore .zip export."""
    if zipfile.is_zipfile(path):
        merged_items: list[dict] = []
        with zipfile.ZipFile(path, "r") as zf:
            meta_names = sorted(
                n
                for n in zf.namelist()
                if not n.endswith("/")
                and os.path.basename(n).lower().startswith("metadata")
                and n.lower().endswith(".json")
            )
            if not meta_names:
                meta_names = sorted(
                    n for n in zf.namelist() if not n.endswith("/") and n.lower().endswith(".json")
                )
            for name in meta_names:
                raw_bytes = zf.read(name)
                parsed = json.loads(raw_bytes.decode("utf-8", errors="replace"))
                if isinstance(parsed, list):
                    merged_items.extend(x for x in parsed if isinstance(x, dict))
                elif isinstance(parsed, dict) and isinstance(parsed.get("items"), list):
                    merged_items.extend(x for x in parsed["items"] if isinstance(x, dict))
        return json.dumps(merged_items, ensure_ascii=False), "omnivore_json"

    with open(path, "rb") as bf:
        head_bytes = bf.read(64)
        bf.seek(0)
        is_binary_plist = head_bytes.startswith(b"bplist00")
        is_xml_plist = path.lower().endswith(".plist") or b"<plist" in head_bytes.lower()
        if is_binary_plist or is_xml_plist:
            plist_root = plistlib.load(bf)
            records = _extract_safari_reading_list_records(plist_root)
            wrapped = {"_goread_plist_kind": "safari_reading_list", "items": records}
            return json.dumps(wrapped, ensure_ascii=False), "safari_reading_list_plist"

    with open(path, "r", encoding="utf-8", errors="replace") as f:
        return f.read(), None


def parse_entries(text: str, fmt: str) -> tuple[list[SavedEntry], int]:
    if fmt == "safari_reading_list_plist":
        return _parse_safari_plist_entries(text)

    if fmt == "goodlinks_json":
        parsed = json.loads(text)
        items = (
            parsed
            if isinstance(parsed, list)
            else (parsed.get("links") or parsed.get("items") or [])
        )
        if not isinstance(items, list):
            raise ValueError("Invalid GoodLinks JSON export: expected array of link objects.")
        return _parse_goodlinks_items(items)

    if fmt == "wallabag_json":
        parsed = json.loads(text)
        items = (
            parsed
            if isinstance(parsed, list)
            else (parsed.get("entries") or parsed.get("items") or [])
        )
        if not isinstance(items, list):
            raise ValueError("Invalid Wallabag JSON export: expected array of entry objects.")
        return _parse_wallabag_items(items)

    if fmt == "omnivore_json":
        parsed = json.loads(text)
        items = parsed if isinstance(parsed, list) else (parsed.get("items") or [])
        if not isinstance(items, list):
            raise ValueError("Invalid Omnivore JSON export: expected array of article metadata objects.")
        return _parse_omnivore_items(items)

    if fmt in ("pocket_html", "bookmarks_html"):
        parser = _BookmarkAndPocketHTMLParser(is_pocket_export=(fmt == "pocket_html"))
        parser.feed(text)
        return parser.entries, parser.skipped_non_http_count

    entries: list[SavedEntry] = []
    skipped_non_http = 0
    reader = csv.DictReader(text.splitlines())
    for idx, row in enumerate(reader):
        norm_row = {(k or "").strip().lower(): (v or "").strip() for k, v in row.items()}
        raw_url = ""
        had_raw_candidate = False
        is_archived = False
        ts = 0

        if fmt == "pocket_csv":
            raw_url = norm_row.get("url", "")
            had_raw_candidate = bool(raw_url)
            status = norm_row.get("status", "unread").lower()
            is_archived = status in ("archive", "archived", "read")
            ts = _parse_timestamp(norm_row.get("time_added"))
        elif fmt == "instapaper_csv":
            raw_url = norm_row.get("url", "")
            had_raw_candidate = bool(raw_url)
            folder = norm_row.get("folder", "unread").lower()
            is_archived = folder in ("archive", "archived")
            ts = _parse_timestamp(norm_row.get("timestamp") or norm_row.get("created"))
        elif fmt == "raindrop_csv":
            raw_url = norm_row.get("url", "")
            had_raw_candidate = bool(raw_url)
            folder = norm_row.get("folder", "").lower()
            tags_lower = {t.strip().lower() for t in (norm_row.get("tags") or "").split(",") if t.strip()}
            leaf_folder = folder.rsplit("/", 1)[-1].strip() if folder else ""
            is_archived = (
                folder in ("archive", "archived", "trash")
                or leaf_folder in ("archive", "archived", "trash")
                or "archived" in tags_lower
                or "archive" in tags_lower
            )
            ts = _parse_timestamp(norm_row.get("created") or norm_row.get("timestamp"))
        elif fmt == "readwise_csv":
            # Prefer external Source URL over readwise.io wrapper URLs
            src_candidate = norm_row.get("source url") or norm_row.get("source_url") or ""
            url_candidate = norm_row.get("url") or ""
            had_raw_candidate = bool(src_candidate or url_candidate)
            chosen = ""
            for cand in (src_candidate, url_candidate):
                canon_cand = canonicalize_web_url(cand)
                if canon_cand:
                    host = (urllib.parse.urlsplit(canon_cand).hostname or "").lower()
                    if not (host == "readwise.io" or host.endswith(".readwise.io")):
                        chosen = canon_cand
                        break
            raw_url = chosen
            loc = (norm_row.get("location") or norm_row.get("folder") or "").lower()
            is_archived = loc in ("archive", "archived")
            ts = _parse_timestamp(
                norm_row.get("saved_at")
                or norm_row.get("saved date")
                or norm_row.get("created_at")
                or norm_row.get("timestamp")
            )
        else:
            raise ValueError(f"Unsupported format: {fmt}")

        canon = canonicalize_web_url(raw_url)
        if not canon:
            if had_raw_candidate:
                skipped_non_http += 1
            continue
        title = norm_row.get("title") or urllib.parse.urlsplit(canon).hostname or canon
        entries.append(
            SavedEntry(
                url=canon,
                title=title,
                is_archived=is_archived,
                timestamp=ts,
                order_index=idx,
            )
        )
    return entries, skipped_non_http


def infer_candidate_feed(url: str) -> tuple[str, str, str] | None:
    """Deterministically infer (title, feed_url, site_url) for known host conventions."""
    split = urllib.parse.urlsplit(url)
    host = (split.hostname or "").lower()
    path_parts = [p for p in split.path.split("/") if p]

    # 1. https://<pub>.substack.com/...
    if host.endswith(".substack.com"):
        sub = host[: -len(".substack.com")]
        if sub and "." not in sub and sub not in RESERVED_SUBSTACK_HOSTS:
            feed_url = f"https://{sub}.substack.com/feed"
            site_url = f"https://{sub}.substack.com"
            return (f"{sub} (Substack)", feed_url, site_url)

    # 2. https://open.substack.com/pub/<pub>/p/...
    if host == "open.substack.com" and len(path_parts) >= 2 and path_parts[0] == "pub":
        pub = path_parts[1].lower()
        if re.fullmatch(r"[a-z0-9-]+", pub) and pub not in RESERVED_SUBSTACK_HOSTS:
            feed_url = f"https://{pub}.substack.com/feed"
            site_url = f"https://{pub}.substack.com"
            return (f"{pub} (Substack)", feed_url, site_url)

    # 3. https://medium.com/@<handle>/...
    if host in ("medium.com", "www.medium.com") and path_parts:
        first = path_parts[0]
        if first.startswith("@") and len(first) > 1 and re.fullmatch(r"@[A-Za-z0-9_.-]+", first):
            feed_url = f"https://medium.com/feed/{first}"
            site_url = f"https://medium.com/{first}"
            return (f"{first} (Medium)", feed_url, site_url)

    return None


def build_opml(feeds: list[CandidateFeed], now: datetime.datetime | None = None) -> str:
    """Emit OPML 2.0 matching GoRead's OPMLCodec.swift schema."""
    dt = (now or datetime.datetime.now(datetime.timezone.utc)).astimezone(
        datetime.timezone.utc
    )
    created = dt.strftime("%a, %d %b %Y %H:%M:%S +0000")
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<opml version="2.0">',
        "  <head>",
        "    <title>GoRead Candidate Subscriptions</title>",
        f"    <dateCreated>{xml_escape(created)}</dateCreated>",
        "  </head>",
        "  <body>",
    ]
    for f in feeds:
        t = xml_escape(f.title)
        xml_u = xml_escape(f.feed_url)
        attrs = f'type="rss" text="{t}" title="{t}" xmlUrl="{xml_u}"'
        if f.site_url.strip():
            attrs += f' htmlUrl="{xml_escape(f.site_url.strip())}"'
        lines.append(f"    <outline {attrs}/>")
    lines.append("  </body>")
    lines.append("</opml>")
    return "\n".join(lines) + "\n"


def build_markdown_reading_list(
    entries: list[SavedEntry],
    detected_format: str = "auto",
    now: datetime.datetime | None = None,
) -> str:
    """Emit a portable Markdown reading queue for GoRead (iOS & Android) or Obsidian."""
    dt = (now or datetime.datetime.now(datetime.timezone.utc)).astimezone(
        datetime.timezone.utc
    )
    iso_utc = dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    lines = [
        "---",
        'title: "Migrated Reading Queue"',
        f"source_format: {detected_format}",
        f"generated_at_utc: {iso_utc}",
        f"item_count: {len(entries)}",
        "tags:",
        "  - goread",
        "  - reading-queue",
        "---",
        "",
        "# Migrated Reading Queue",
        "",
    ]
    if not entries:
        lines.append("_No unread HTTP(S) items matched._")
        return "\n".join(lines) + "\n"

    for e in entries:
        host = (urllib.parse.urlsplit(e.url).hostname or "").lower()
        if host.startswith("www."):
            host = host[4:]
        raw_title = re.sub(r"\s+", " ", (e.title or "").strip())
        if not raw_title:
            raw_title = host or e.url
        safe_title = (
            raw_title.replace("\\", "\\\\")
            .replace("[", "\\[")
            .replace("]", "\\]")
        )
        meta_parts = [p for p in (host,) if p]
        if e.timestamp > 0:
            date_str = datetime.datetime.fromtimestamp(
                e.timestamp, tz=datetime.timezone.utc
            ).strftime("%Y-%m-%d")
            meta_parts.append(date_str)
        suffix = f" ({' · '.join(meta_parts)})" if meta_parts else ""
        lines.append(f"- [ ] [{safe_title}]({e.url}){suffix}")
    return "\n".join(lines) + "\n"


def process_migration(
    text: str,
    fmt: str = "auto",
    include_archived: bool = False,
    limit: int = 10,
) -> dict:
    text = text.lstrip("\ufeff")
    detected = detect_format(text, fmt)
    raw_entries, skipped_non_http = parse_entries(text, detected)

    # Infer candidate feeds across all valid saved web URLs before unread filtering/capping
    feed_map: dict[str, CandidateFeed] = {}
    seen_for_feeds: set[str] = set()
    for e in raw_entries:
        if e.url in seen_for_feeds:
            continue
        seen_for_feeds.add(e.url)
        inferred = infer_candidate_feed(e.url)
        if inferred:
            title, feed_url, site_url = inferred
            if feed_url in feed_map:
                feed_map[feed_url].saved_article_count += 1
            else:
                feed_map[feed_url] = CandidateFeed(
                    title=title,
                    feed_url=feed_url,
                    site_url=site_url,
                    saved_article_count=1,
                )

    candidate_feeds = sorted(
        feed_map.values(),
        key=lambda x: (-x.saved_article_count, x.feed_url),
    )

    eligible = [e for e in raw_entries if include_archived or not e.is_archived]
    # Sort newest-first when timestamps exist; preserve original relative order on ties
    has_any_ts = any(e.timestamp > 0 for e in eligible)
    if has_any_ts:
        eligible.sort(key=lambda e: (-e.timestamp, e.order_index))

    dedup_unread: list[SavedEntry] = []
    seen_urls: set[str] = set()
    for e in eligible:
        if e.url in seen_urls:
            continue
        seen_urls.add(e.url)
        dedup_unread.append(e)

    selected = dedup_unread[: max(0, limit)]
    return {
        "detected_format": detected,
        "total_valid_web_rows": len(raw_entries),
        "skipped_non_http_rows": skipped_non_http,
        "unique_eligible_unread": len(dedup_unread),
        "selected_count": len(selected),
        "limit": limit,
        "selected_entries": selected,
        "candidate_inferred_feeds": candidate_feeds,
    }


def build_stats_summary(result: dict, show_urls: bool = False) -> dict:
    """Build JSON stats summary (omits raw URLs by default for zero-PII hygiene)."""
    summary: dict = {
        "detected_format": result["detected_format"],
        "total_valid_web_rows": result["total_valid_web_rows"],
        "skipped_non_http_rows": result["skipped_non_http_rows"],
        "unique_eligible_candidates": result["unique_eligible_unread"],
        "selected_url_count": result["selected_count"],
        "limit": result["limit"],
        "candidate_inferred_feed_count": len(result["candidate_inferred_feeds"]),
        "note": (
            "Selects up to --limit candidate HTTP(S) links (excluding Archive/Read rows; "
            "newer timestamps prioritized when present, original order preserved otherwise). "
            "Preview the output list manually and test with 3-5 public HTTP(S) links first. "
            "Migration transfers web URLs only (does not preserve unread state, highlights/notes, "
            "reading progress, or non-HTTP items like instapaper-private://). Open GoRead once on "
            "Wi-Fi after running the Shortcut so pending article bodies finish downloading."
        ),
    }
    if show_urls:
        summary["candidate_inferred_feeds"] = [
            {
                "title": f.title,
                "feed_url": f.feed_url,
                "site_url": f.site_url,
                "saved_article_count": f.saved_article_count,
            }
            for f in result["candidate_inferred_feeds"]
        ]
        summary["selected_urls"] = [e.url for e in result["selected_entries"]]
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Convert local read-later exports into GoRead Shortcut URL batches and candidate OPML feeds."
    )
    parser.add_argument("--input", required=True, help="Path to local CSV or HTML export file")
    parser.add_argument(
        "--format",
        default="auto",
        choices=[
            "auto",
            "instapaper_csv",
            "pocket_csv",
            "pocket_html",
            "readwise_csv",
            "omnivore_json",
            "goodlinks_json",
            "wallabag_json",
            "safari_reading_list_plist",
            "raindrop_csv",
            "bookmarks_html",
        ],
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=10,
        help="Max candidate HTTP(S) URLs to emit (default: 10; try 3-5 first)",
    )
    parser.add_argument(
        "--include-archived",
        action="store_true",
        help="Include Archive/Read rows instead of excluding them",
    )
    parser.add_argument("--urls-out", help="Write newline-separated canonical URLs to file")
    parser.add_argument("--opml-out", help="Write candidate inferred feeds OPML 2.0 to file")
    parser.add_argument(
        "--markdown-out",
        help="Write portable Markdown reading queue (.md) for GoRead (Android/iOS) or Obsidian",
    )
    parser.add_argument(
        "--stats",
        action="store_true",
        help="Print aggregate JSON summary (redacts URLs unless --show-urls is set)",
    )
    parser.add_argument(
        "--show-urls",
        action="store_true",
        help="Include selected URLs and inferred feed URLs in --stats JSON output",
    )
    args = parser.parse_args()

    if not os.path.isfile(args.input):
        print(f"Error: input file not found: {args.input}", file=sys.stderr)
        return 1

    content, forced_fmt = load_export_text(args.input)
    effective_fmt = args.format if args.format != "auto" else (forced_fmt or "auto")

    result = process_migration(
        content,
        fmt=effective_fmt,
        include_archived=args.include_archived,
        limit=args.limit,
    )

    urls_text = "\n".join(e.url for e in result["selected_entries"])
    if urls_text:
        urls_text += "\n"

    if args.urls_out:
        with open(args.urls_out, "w", encoding="utf-8") as f:
            f.write(urls_text)

    if args.opml_out:
        opml_xml = build_opml(result["candidate_inferred_feeds"])
        with open(args.opml_out, "w", encoding="utf-8") as f:
            f.write(opml_xml)

    if args.markdown_out:
        md_text = build_markdown_reading_list(
            result["selected_entries"],
            detected_format=result["detected_format"],
        )
        with open(args.markdown_out, "w", encoding="utf-8") as f:
            f.write(md_text)

    if args.stats or (not args.urls_out and not args.opml_out and not args.markdown_out):
        summary = build_stats_summary(result, show_urls=args.show_urls)
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
