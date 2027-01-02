#!/usr/bin/env python3
"""Zero-dependency local RSS/Atom/JSON Feed & OPML offline-readiness estimator for GoRead.

Inspects local RSS 2.0 XML, Atom XML, JSON Feed (.json), or OPML 2.0 (.opml/.xml)
files and estimates how GoRead's two-stage feed refresh pipeline
(`FeedParser.swift` + `FeedRefreshService.swift`) will handle each feed item
before Airplane Mode:

  1) Web URL resolution BEFORE per-refresh item window (`FeedParser.swift#L384-L389`,
     `#L458-L468`, `#L804-L808` + `FeedRefreshService.swift#L428`):
     GoRead skips feed entries that do not resolve to a valid HTTP(S) web URL during
     feed parsing (`skipped_no_resolvable_web_url`), and THEN inspects at most the
     first 15 valid-URL items (`items.prefix(15)`) in feed order.

  2) Stage 1 — FeedParser HTML candidate selection:
     - XML (RSS / Atom, `FeedParser.swift#L814-L822`): prefers explicit content
       (`<content:encoded>`, Atom `<content>`); otherwise falls back to `<description>`
       or Atom `<summary>` ONLY when it contains HTML tags (`<` and `>`) OR has raw
       length >= 200 chars.
     - JSON Feed (`FeedParser.swift#L393-L418`): ONLY `content_html` (on an entry with
       a resolvable HTTP(S) `url` or `external_url`) becomes `ParsedFeedItem.contentHTML`.
       `content_text` and `summary` are used strictly as `ParsedFeedItem.summary`
       fallback and queue web extraction (`queued_web_fetch`).

  3) Stage 2 — Translatable prose character gate (`FeedRefreshService.swift#L468-L494`):
     - Strips non-translatable blocks (`<pre>`, `<table>`, `<script>`, `<style>`,
       `<noscript>`, standalone `<code>` blocks) and joins prose blocks with `" "`.
     - Reddit feeds/items (`reddit.com` or `*.reddit.com`) set `prefersInlineContent`
       and adopt any non-empty inline HTML directly (`reddit_inline_adopted`).
     - Non-Reddit items with >= 200 translatable prose characters adopt the feed's
       inline HTML directly (`inline_adopted_ge_200`) unless inline import fails. If
       truncation/paywall cues appear (e.g. Substack/Ghost/Medium teasers >= 200 chars),
       flags `inline_preview_risk_ge_200`.
     - Non-Reddit items with < 200 translatable prose characters (or nil Stage 1 HTML)
       queue `scheduleBackgroundParse` (`queued_web_fetch`).

Boundary & safety note:
Plain-text or linkless entries can still conform to JSON Feed 1.1. Preflight results
are a Python stdlib static approximation (not iOS device proof) and do NOT guarantee
an article has been saved offline. Before going offline, confirm the article is imported
in GoRead and open it in Airplane Mode to check that the body is complete.
URLs and titles are redacted by default unless `--show-urls` is explicitly passed.
"""

from __future__ import annotations

import argparse
import html.parser
import json
import os
import re
import sys
import urllib.parse
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from typing import Iterable

DEFAULT_MAX_ITEMS = 15
INLINE_PROSE_THRESHOLD = 200

BLOCK_BREAK_TAGS: frozenset[str] = frozenset(
    {
        "p",
        "div",
        "article",
        "section",
        "header",
        "footer",
        "blockquote",
        "li",
        "ul",
        "ol",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "br",
        "hr",
        "figure",
        "figcaption",
    }
)

NON_TRANSLATABLE_SKIP_TAGS: frozenset[str] = frozenset(
    {
        "pre",
        "table",
        "script",
        "style",
        "noscript",
        "svg",
        "math",
        "iframe",
    }
)

PREVIEW_TRUNCATION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(
        r"\b(continue reading|keep reading|read more|read the full (story|post|article)|full (story|article) on)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(this post is for (paid|paying) subscribers|subscribe to (continue|read)|paid subscribers only|upgrade to paid)\b",
        re.IGNORECASE,
    ),
    re.compile(r"(\[\.{3}\]|\[…\])\s*$"),
)


def is_reddit_url(raw_url: str | None) -> bool:
    """Mirrors FeedParser.isRedditHost in FeedParser.swift#L835-L841."""
    if not raw_url:
        return False
    try:
        parsed = urllib.parse.urlsplit(raw_url.strip())
    except ValueError:
        return False
    host = (parsed.hostname or "").lower()
    return host == "reddit.com" or host.endswith(".reddit.com")


def is_http_url(raw_url: str | None) -> bool:
    if not raw_url:
        return False
    try:
        parsed = urllib.parse.urlsplit(raw_url.strip())
    except ValueError:
        return False
    return parsed.scheme.lower() in ("http", "https") and bool(parsed.hostname)


def resolve_web_url(raw_url: str | None, base_url: str = "") -> str | None:
    """Mirrors FeedParser.resolveWebURL(_:relativeTo:) in FeedParser.swift#L458-L468."""
    trimmed = (raw_url or "").strip()
    if not trimmed:
        return None
    try:
        split_raw = urllib.parse.urlsplit(trimmed)
    except ValueError:
        return None

    if split_raw.scheme:
        if split_raw.scheme.lower() not in ("http", "https") or not split_raw.hostname:
            return None
        return trimmed

    # Scheme-less / relative reference requires a valid HTTP(S) base URL
    base_trimmed = (base_url or "").strip()
    if not is_http_url(base_trimmed):
        return None
    resolved = urllib.parse.urljoin(base_trimmed, trimmed)
    return resolved if is_http_url(resolved) else None


def normalize_feed_url_key(raw_url: str) -> str:
    parsed = urllib.parse.urlsplit(raw_url.strip())
    scheme = parsed.scheme.lower()
    netloc = parsed.netloc.lower()
    path = parsed.path or "/"
    if path != "/" and path.endswith("/"):
        path = path.rstrip("/")
    return urllib.parse.urlunsplit((scheme, netloc, path, parsed.query, ""))


class _TranslatableProseExtractor(html.parser.HTMLParser):
    """Approximates ArticleBlock.compactMap(\\.translatableText).joined(separator: ' ')."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._skip_stack: list[str] = []
        self._blocks: list[list[tuple[str, bool]]] = [[]]
        self._in_code_depth: int = 0

    def _flush_block(self) -> None:
        if self._blocks[-1]:
            self._blocks.append([])

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        lower = tag.lower()
        if self._skip_stack:
            if lower in NON_TRANSLATABLE_SKIP_TAGS:
                self._skip_stack.append(lower)
            return
        if lower in NON_TRANSLATABLE_SKIP_TAGS:
            self._flush_block()
            self._skip_stack.append(lower)
            return
        if lower == "code":
            self._in_code_depth += 1
            return
        if lower in BLOCK_BREAK_TAGS:
            self._flush_block()

    def handle_endtag(self, tag: str) -> None:
        lower = tag.lower()
        if self._skip_stack:
            if lower == self._skip_stack[-1]:
                self._skip_stack.pop()
            elif lower in self._skip_stack:
                while self._skip_stack and self._skip_stack[-1] != lower:
                    self._skip_stack.pop()
                if self._skip_stack:
                    self._skip_stack.pop()
            return
        if lower == "code" and self._in_code_depth > 0:
            self._in_code_depth -= 1
            return
        if lower in BLOCK_BREAK_TAGS:
            self._flush_block()

    def handle_data(self, data: str) -> None:
        if self._skip_stack:
            return
        if data:
            self._blocks[-1].append((data, self._in_code_depth > 0))

    def translatable_prose(self) -> tuple[str, list[str]]:
        prose_segments: list[str] = []
        for segments in self._blocks:
            if not segments:
                continue
            non_ws = [(text, is_code) for text, is_code in segments if text.strip()]
            if not non_ws:
                continue
            if all(is_code for _, is_code in non_ws):
                continue
            joined = "".join(text for text, _ in segments)
            collapsed = re.sub(r"\s+", " ", joined).strip()
            if collapsed:
                prose_segments.append(collapsed)
        return " ".join(prose_segments), prose_segments


class _InlineSvgCounter(html.parser.HTMLParser):
    """Counts top-level inline <svg> vector diagram blocks (ignoring nested <svg> or script/style)."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._svg_depth = 0
        self._muted_depth = 0
        self.top_level_svg_count = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        lower = tag.lower()
        if lower in ("script", "style", "noscript"):
            self._muted_depth += 1
            return
        if self._muted_depth > 0:
            return
        if lower == "svg":
            if self._svg_depth == 0:
                self.top_level_svg_count += 1
            self._svg_depth += 1

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        lower = tag.lower()
        if self._muted_depth == 0 and lower == "svg" and self._svg_depth == 0:
            self.top_level_svg_count += 1

    def handle_endtag(self, tag: str) -> None:
        lower = tag.lower()
        if lower in ("script", "style", "noscript") and self._muted_depth > 0:
            self._muted_depth -= 1
            return
        if lower == "svg" and self._svg_depth > 0:
            self._svg_depth -= 1


def count_inline_svg_blocks(raw_html_or_text: str) -> int:
    if "<svg" not in raw_html_or_text.lower():
        return 0
    counter = _InlineSvgCounter()
    counter.feed(raw_html_or_text)
    counter.close()
    return counter.top_level_svg_count


def extract_translatable_prose(raw_html_or_text: str) -> tuple[str, list[str]]:
    if "<" not in raw_html_or_text and ">" not in raw_html_or_text:
        collapsed = re.sub(r"\s+", " ", raw_html_or_text).strip()
        return (collapsed, [collapsed] if collapsed else [])
    parser = _TranslatableProseExtractor()
    parser.feed(raw_html_or_text)
    parser.close()
    return parser.translatable_prose()


def has_preview_truncation_cue(prose_text: str, blocks: list[str]) -> bool:
    if not prose_text:
        return False
    tail_window = " ".join(blocks[-2:]) if blocks else prose_text[-400:]
    for pattern in PREVIEW_TRUNCATION_PATTERNS:
        if pattern.search(tail_window):
            return True
    if len(prose_text) < 900 and prose_text.rstrip().endswith(("...", "…")):
        return True
    return False


@dataclass
class RawFeedItem:
    raw_index_1based: int
    title: str
    raw_url: str
    explicit_content: str
    description: str
    allow_description_fallback: bool = True


@dataclass
class EvaluatedItem:
    index_1based: int
    raw_index_1based: int
    title: str
    url: str
    stage1_source: str  # "explicit_content" | "description_fallback" | "none"
    translatable_prose_chars: int
    prefers_inline_reddit: bool
    verdict: str  # "inline_adopted_ge_200" | "reddit_inline_adopted" | "queued_web_fetch"
    preview_truncation_warning: bool
    reason: str
    inline_svg_count: int = 0


@dataclass
class FeedAuditReport:
    path: str
    format_kind: str  # "rss2" | "atom" | "json_feed"
    feed_title: str
    feed_source_url: str
    total_items_in_feed: int
    skipped_no_resolvable_web_url: int
    valid_web_url_items: int
    evaluated_prefix_count: int
    beyond_prefix_skipped: int
    inline_adopted_ge_200_count: int
    inline_preview_risk_ge_200_count: int
    reddit_inline_adopted_count: int
    queued_web_fetch_count: int
    items: list[EvaluatedItem] = field(default_factory=list)
    total_inline_svg_blocks: int = 0


@dataclass
class OPMLAuditReport:
    path: str
    total_feed_outlines: int
    valid_http_feeds: int
    unique_http_feeds: int
    duplicate_feeds: int
    skipped_non_http_or_empty: int
    reddit_feeds: int
    newsletter_platform_feeds: int
    feed_urls: list[tuple[str, str]] = field(default_factory=list)


@dataclass(frozen=True)
class DiscoveredFeedLink:
    feed_type: str  # "rss2" | "atom" | "json_feed" | "xml_feed"
    mime_type: str
    title: str
    raw_href: str
    resolved_url: str | None


@dataclass(frozen=True)
class HTMLDiscoveryReport:
    path: str
    page_title: str
    base_url: str
    total_alternate_feed_tags: int
    resolved_http_feeds: int
    unique_http_feeds: int
    unresolved_relative_feeds: int
    discovered: list[DiscoveredFeedLink] = field(default_factory=list)
    inline_svg_blocks: int = 0


def _local_name(tag: str) -> str:
    if "}" in tag:
        return tag.rsplit("}", 1)[1].lower()
    if ":" in tag:
        return tag.rsplit(":", 1)[1].lower()
    return tag.lower()


def _namespace_uri(tag: str) -> str:
    if tag.startswith("{") and "}" in tag:
        return tag[1 : tag.index("}")].lower()
    return ""


def _elem_text(elem: ET.Element) -> str:
    elem_type = (elem.attrib.get("type") or "").lower()
    if elem_type == "xhtml" or (not (elem.text or "").strip() and len(elem) > 0):
        inner_parts: list[str] = []
        if elem.text:
            inner_parts.append(elem.text)
        for child in elem:
            inner_parts.append(ET.tostring(child, encoding="unicode", method="html"))
        return "".join(inner_parts).strip()
    return "".join(elem.itertext()).strip()


def evaluate_feed_item(
    index_1based: int,
    raw_item: RawFeedItem,
    resolved_url: str,
    feed_source_url: str = "",
    threshold: int = INLINE_PROSE_THRESHOLD,
) -> EvaluatedItem:
    prefers_reddit = is_reddit_url(feed_source_url) or is_reddit_url(resolved_url)
    explicit = (raw_item.explicit_content or "").strip()
    desc = (raw_item.description or "").strip()

    if explicit:
        candidate_html: str | None = explicit
        stage1_source = "explicit_content"
    elif (
        raw_item.allow_description_fallback
        and desc
        and (("<" in desc and ">" in desc) or len(desc) >= threshold)
    ):
        candidate_html = desc
        stage1_source = "description_fallback"
    else:
        candidate_html = None
        stage1_source = "none"

    if candidate_html is None:
        reason = (
            "json_feed_no_content_html_plain_text_is_summary_only"
            if not raw_item.allow_description_fallback
            else "stage1_no_explicit_content_and_plain_description_lt_200"
        )
        return EvaluatedItem(
            index_1based=index_1based,
            raw_index_1based=raw_item.raw_index_1based,
            title=raw_item.title,
            url=resolved_url,
            stage1_source=stage1_source,
            translatable_prose_chars=0,
            prefers_inline_reddit=prefers_reddit,
            verdict="queued_web_fetch",
            preview_truncation_warning=False,
            reason=reason,
        )

    prose_text, blocks = extract_translatable_prose(candidate_html)
    prose_len = len(prose_text)
    svg_count = count_inline_svg_blocks(candidate_html)

    if prefers_reddit:
        if prose_len > 0:
            return EvaluatedItem(
                index_1based=index_1based,
                raw_index_1based=raw_item.raw_index_1based,
                title=raw_item.title,
                url=resolved_url,
                stage1_source=stage1_source,
                translatable_prose_chars=prose_len,
                prefers_inline_reddit=True,
                verdict="reddit_inline_adopted",
                preview_truncation_warning=False,
                reason="reddit_host_prefers_inline_content",
                inline_svg_count=svg_count,
            )
        return EvaluatedItem(
            index_1based=index_1based,
            raw_index_1based=raw_item.raw_index_1based,
            title=raw_item.title,
            url=resolved_url,
            stage1_source=stage1_source,
            translatable_prose_chars=0,
            prefers_inline_reddit=True,
            verdict="queued_web_fetch",
            preview_truncation_warning=False,
            reason="empty_translatable_prose",
            inline_svg_count=svg_count,
        )

    if prose_len >= threshold:
        truncation_risk = has_preview_truncation_cue(prose_text, blocks)
        return EvaluatedItem(
            index_1based=index_1based,
            raw_index_1based=raw_item.raw_index_1based,
            title=raw_item.title,
            url=resolved_url,
            stage1_source=stage1_source,
            translatable_prose_chars=prose_len,
            prefers_inline_reddit=False,
            verdict="inline_adopted_ge_200",
            preview_truncation_warning=truncation_risk,
            reason=(
                "inline_adopted_but_preview_truncation_cue_detected"
                if truncation_risk
                else "inline_adopted_translatable_prose_ge_200"
            ),
            inline_svg_count=svg_count,
        )

    return EvaluatedItem(
        index_1based=index_1based,
        raw_index_1based=raw_item.raw_index_1based,
        title=raw_item.title,
        url=resolved_url,
        stage1_source=stage1_source,
        translatable_prose_chars=prose_len,
        prefers_inline_reddit=False,
        verdict="queued_web_fetch",
        preview_truncation_warning=False,
        reason="translatable_prose_lt_200_after_stripping_code_and_tables",
        inline_svg_count=svg_count,
    )


def _parse_json_feed(raw_text: str) -> tuple[str, str, list[RawFeedItem]]:
    """Mirrors FeedParser.parseJSONFeed in FeedParser.swift#L365-L423.

    Note: In GoRead's JSON Feed parser, ONLY `content_html` populates
    `ParsedFeedItem.contentHTML`; `content_text` and `summary` only populate
    `ParsedFeedItem.summary` (`allow_description_fallback=False`).
    """
    payload = json.loads(raw_text)
    if not isinstance(payload, dict) or not isinstance(payload.get("items"), list):
        raise ValueError("JSON file is not a valid JSON Feed (missing 'items' list).")
    feed_title = str(payload.get("title") or "").strip()
    feed_url = str(payload.get("feed_url") or payload.get("home_page_url") or "").strip()
    items: list[RawFeedItem] = []
    raw_idx = 0
    for entry in payload["items"]:
        if not isinstance(entry, dict):
            continue
        raw_idx += 1
        title = str(entry.get("title") or "").strip()
        raw_url = (
            str(entry.get("url") or "").strip()
            or str(entry.get("external_url") or "").strip()
        )
        content_html = (
            entry.get("content_html").strip()
            if isinstance(entry.get("content_html"), str)
            else ""
        )
        content_text = (
            entry.get("content_text").strip()
            if isinstance(entry.get("content_text"), str)
            else ""
        )
        summary = (
            entry.get("summary").strip()
            if isinstance(entry.get("summary"), str)
            else ""
        ) or content_text
        items.append(
            RawFeedItem(
                raw_index_1based=raw_idx,
                title=title,
                raw_url=raw_url,
                explicit_content=content_html,
                description=summary,
                allow_description_fallback=False,
            )
        )
    return feed_title, feed_url, items


def _parse_rss_items(channel_or_root: ET.Element) -> tuple[str, str, list[RawFeedItem]]:
    feed_title = ""
    feed_url = ""
    raw_items: list[RawFeedItem] = []

    container = channel_or_root
    for child in channel_or_root:
        if _local_name(child.tag) == "channel":
            container = child
            break

    raw_idx = 0
    for child in container:
        lname = _local_name(child.tag)
        if lname == "title" and not feed_title:
            feed_title = _elem_text(child)
        elif lname == "link" and not feed_url:
            href = (child.attrib.get("href") or "").strip()
            text_val = _elem_text(child)
            feed_url = href or text_val
        elif lname == "item":
            raw_idx += 1
            raw_items.append(_extract_rss_item(raw_idx, child))

    if container is not channel_or_root and not raw_items:
        for child in channel_or_root:
            if _local_name(child.tag) == "item":
                raw_idx += 1
                raw_items.append(_extract_rss_item(raw_idx, child))

    return feed_title, feed_url, raw_items


def _extract_rss_item(raw_idx: int, item_elem: ET.Element) -> RawFeedItem:
    title = ""
    link = ""
    guid_candidate = ""
    explicit_content = ""
    description = ""
    for child in item_elem:
        lname = _local_name(child.tag)
        ns = _namespace_uri(child.tag)
        if lname == "title" and not title:
            title = _elem_text(child)
        elif lname == "link" and not link:
            link = (child.attrib.get("href") or "").strip() or _elem_text(child)
        elif lname == "guid" and not guid_candidate:
            guid_candidate = _elem_text(child)
        elif lname == "encoded" and (
            "content" in ns or "purl.org/rss/1.0/modules/content" in ns or not ns
        ):
            explicit_content = _elem_text(child)
        elif lname == "content" and not explicit_content:
            if not child.attrib.get("url"):
                explicit_content = _elem_text(child)
        elif lname in ("description", "summary") and not description:
            description = _elem_text(child)
    return RawFeedItem(
        raw_index_1based=raw_idx,
        title=title,
        raw_url=link or guid_candidate,
        explicit_content=explicit_content,
        description=description,
        allow_description_fallback=True,
    )


def _parse_atom_feed(root: ET.Element) -> tuple[str, str, list[RawFeedItem]]:
    feed_title = ""
    feed_url = ""
    fallback_url = ""
    items: list[RawFeedItem] = []

    raw_idx = 0
    for child in root:
        lname = _local_name(child.tag)
        if lname == "title" and not feed_title:
            feed_title = _elem_text(child)
        elif lname == "link":
            rel = (child.attrib.get("rel") or "alternate").lower()
            href = (child.attrib.get("href") or "").strip() or _elem_text(child)
            if rel == "self" and href:
                feed_url = href
            elif rel == "alternate" and href and not fallback_url:
                fallback_url = href
        elif lname == "entry":
            raw_idx += 1
            entry_title = ""
            entry_alt_url = ""
            entry_id = ""
            entry_content = ""
            entry_summary = ""
            for sub in child:
                slname = _local_name(sub.tag)
                if slname == "title" and not entry_title:
                    entry_title = _elem_text(sub)
                elif slname == "link":
                    rel_attr = sub.attrib.get("rel")
                    rel = (rel_attr or "alternate").strip().lower()
                    href = (sub.attrib.get("href") or "").strip() or _elem_text(sub)
                    if (rel == "alternate" or rel_attr is None) and href:
                        if not entry_alt_url or (rel_attr and rel_attr.lower() == "alternate"):
                            entry_alt_url = href
                elif slname == "id" and not entry_id:
                    entry_id = _elem_text(sub)
                elif slname in ("content", "encoded") and not entry_content:
                    entry_content = _elem_text(sub)
                elif slname in ("summary", "description") and not entry_summary:
                    entry_summary = _elem_text(sub)
            items.append(
                RawFeedItem(
                    raw_index_1based=raw_idx,
                    title=entry_title,
                    raw_url=entry_alt_url or entry_id,
                    explicit_content=entry_content,
                    description=entry_summary,
                    allow_description_fallback=True,
                )
            )
    return feed_title, (feed_url or fallback_url), items


def parse_opml_root(path: str, root: ET.Element) -> OPMLAuditReport:
    total_outlines = 0
    valid_http = 0
    skipped = 0
    duplicates = 0
    reddit_count = 0
    newsletter_count = 0
    seen_keys: set[str] = set()
    kept_feeds: list[tuple[str, str]] = []

    for outline in root.iter():
        if _local_name(outline.tag) != "outline":
            continue
        xml_url = ""
        title_attr = ""
        for k, v in outline.attrib.items():
            kl = k.lower()
            if kl == "xmlurl":
                xml_url = (v or "").strip()
            elif kl in ("title", "text") and not title_attr:
                title_attr = (v or "").strip()
        if not xml_url and len(outline) > 0:
            continue
        if not xml_url and "type" not in {k.lower() for k in outline.attrib}:
            continue
        total_outlines += 1
        if not is_http_url(xml_url):
            skipped += 1
            continue
        valid_http += 1
        norm_key = normalize_feed_url_key(xml_url)
        if norm_key in seen_keys:
            duplicates += 1
            continue
        seen_keys.add(norm_key)
        kept_feeds.append((title_attr, xml_url))
        if is_reddit_url(xml_url):
            reddit_count += 1
        host = (urllib.parse.urlsplit(xml_url).hostname or "").lower()
        if any(
            token in host
            for token in (
                "substack.com",
                "medium.com",
                "beehiiv.com",
                "ghost.io",
                "buttondown.email",
            )
        ):
            newsletter_count += 1

    return OPMLAuditReport(
        path=path,
        total_feed_outlines=total_outlines,
        valid_http_feeds=valid_http,
        unique_http_feeds=len(kept_feeds),
        duplicate_feeds=duplicates,
        skipped_non_http_or_empty=skipped,
        reddit_feeds=reddit_count,
        newsletter_platform_feeds=newsletter_count,
        feed_urls=kept_feeds,
    )


_FEED_MIME_KIND_MAP: dict[str, str] = {
    "application/rss+xml": "rss2",
    "application/rdf+xml": "rss2",
    "text/rss+xml": "rss2",
    "application/atom+xml": "atom",
    "text/atom+xml": "atom",
    "application/feed+json": "json_feed",
    "application/json": "json_feed",
    "application/xml": "xml_feed",
    "text/xml": "xml_feed",
}


class _HTMLFeedAutodiscoveryParser(html.parser.HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.in_title = False
        self.title_chunks: list[str] = []
        self.base_href = ""
        self.raw_links: list[tuple[str, str, str, str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        lower_tag = tag.lower()
        attr_map = {k.lower(): (v or "").strip() for k, v in attrs if k}
        if lower_tag == "title":
            self.in_title = True
            return
        if lower_tag == "base" and not self.base_href:
            href = attr_map.get("href", "")
            if href:
                self.base_href = href
            return
        if lower_tag != "link":
            return
        rel_tokens = {tok.lower() for tok in attr_map.get("rel", "").split() if tok}
        if "alternate" not in rel_tokens:
            return
        raw_type = attr_map.get("type", "").split(";", 1)[0].strip().lower()
        kind = _FEED_MIME_KIND_MAP.get(raw_type)
        if kind is None:
            return
        href = attr_map.get("href", "")
        if not href:
            return
        # Exclude non-feed application/json endpoints (WordPress wp-json REST / oEmbed)
        if re.search(r"wp-json|oembed", href, re.IGNORECASE):
            return
        if raw_type == "application/json" and not re.search(
            r"feed|json", href, re.IGNORECASE
        ):
            return
        self.raw_links.append((kind, raw_type, attr_map.get("title", ""), href))

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "title":
            self.in_title = False

    def handle_data(self, data: str) -> None:
        if self.in_title:
            self.title_chunks.append(data)


def discover_html_feeds(
    path: str,
    raw_html: str,
    source_url_override: str = "",
) -> HTMLDiscoveryReport:
    """Offline <link rel=\"alternate\"> RSS/Atom/JSON Feed autodiscovery for saved HTML pages."""
    parser = _HTMLFeedAutodiscoveryParser()
    parser.feed(raw_html)
    page_title = re.sub(r"\s+", " ", "".join(parser.title_chunks)).strip()
    effective_base = source_url_override.strip()
    if parser.base_href:
        resolved_base = resolve_web_url(parser.base_href, base_url=effective_base)
        if resolved_base:
            effective_base = resolved_base

    discovered: list[DiscoveredFeedLink] = []
    seen_keys: set[str] = set()
    resolved_count = 0
    unresolved_rel = 0

    for kind, mime, link_title, raw_href in parser.raw_links:
        resolved = resolve_web_url(raw_href, base_url=effective_base)
        if resolved is not None:
            resolved_count += 1
            norm_key = normalize_feed_url_key(resolved)
            if norm_key in seen_keys:
                continue
            seen_keys.add(norm_key)
        else:
            split = urllib.parse.urlsplit(raw_href)
            if not split.scheme:
                unresolved_rel += 1
        eff_title = link_title or page_title
        discovered.append(
            DiscoveredFeedLink(
                feed_type=kind,
                mime_type=mime,
                title=eff_title,
                raw_href=raw_href,
                resolved_url=resolved,
            )
        )

    return HTMLDiscoveryReport(
        path=path,
        page_title=page_title,
        base_url=effective_base,
        total_alternate_feed_tags=len(parser.raw_links),
        resolved_http_feeds=resolved_count,
        unique_http_feeds=len(seen_keys),
        unresolved_relative_feeds=unresolved_rel,
        discovered=discovered,
        inline_svg_blocks=count_inline_svg_blocks(raw_html),
    )


def _xml_attr_escape(s: str) -> str:
    return (
        (s or "")
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
        .replace("'", "&apos;")
    )


def build_discovered_opml(
    reports: Iterable[FeedAuditReport | OPMLAuditReport | HTMLDiscoveryReport],
) -> str:
    """Emit deduplicated OPML 2.0 outlines collected across audited HTML/OPML/Feed files."""
    seen: set[str] = set()
    pairs: list[tuple[str, str, str]] = []
    for rep in reports:
        if isinstance(rep, HTMLDiscoveryReport):
            for d in rep.discovered:
                if d.resolved_url:
                    nk = normalize_feed_url_key(d.resolved_url)
                    if nk not in seen:
                        seen.add(nk)
                        pairs.append((d.title or d.resolved_url, d.resolved_url, rep.base_url))
        elif isinstance(rep, OPMLAuditReport):
            for t, u in rep.feed_urls:
                if u:
                    nk = normalize_feed_url_key(u)
                    if nk not in seen:
                        seen.add(nk)
                        pairs.append((t or u, u, ""))
        elif isinstance(rep, FeedAuditReport):
            if rep.feed_source_url:
                resolved = resolve_web_url(rep.feed_source_url)
                if resolved:
                    nk = normalize_feed_url_key(resolved)
                    if nk not in seen:
                        seen.add(nk)
                        pairs.append((rep.feed_title or resolved, resolved, ""))

    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<opml version="2.0">',
        "  <head>",
        "    <title>GoRead Discovered Feeds</title>",
        "  </head>",
        "  <body>",
    ]
    for title, xml_url, html_url in pairs:
        t = _xml_attr_escape(title)
        u = _xml_attr_escape(xml_url)
        attrs = f'type="rss" text="{t}" title="{t}" xmlUrl="{u}"'
        if html_url and is_http_url(html_url):
            attrs += f' htmlUrl="{_xml_attr_escape(html_url)}"'
        lines.append(f"    <outline {attrs}/>")
    lines.append("  </body>")
    lines.append("</opml>")
    return "\n".join(lines) + "\n"


def audit_file(
    path: str,
    max_items: int = DEFAULT_MAX_ITEMS,
    source_url_override: str = "",
) -> FeedAuditReport | OPMLAuditReport | HTMLDiscoveryReport:
    with open(path, "r", encoding="utf-8-sig", errors="replace") as fh:
        raw_text = fh.read()

    stripped = raw_text.lstrip()
    if re.match(r"<!doctype\s+html\b|<html[\s>]", stripped, re.IGNORECASE):
        return discover_html_feeds(path, stripped, source_url_override=source_url_override)

    if stripped.startswith("{"):
        feed_title, feed_url, raw_items = _parse_json_feed(stripped)
        format_kind = "json_feed"
    else:
        try:
            root = ET.fromstring(stripped)
        except ET.ParseError:
            if re.search(r"<(?:head|body|link)\b", stripped, re.IGNORECASE):
                return discover_html_feeds(
                    path, stripped, source_url_override=source_url_override
                )
            raise
        root_name = _local_name(root.tag)
        if root_name == "html":
            return discover_html_feeds(path, stripped, source_url_override=source_url_override)
        if root_name == "opml":
            return parse_opml_root(path, root)
        if root_name == "feed":
            feed_title, feed_url, raw_items = _parse_atom_feed(root)
            format_kind = "atom"
        elif root_name in ("rss", "rdf", "channel"):
            feed_title, feed_url, raw_items = _parse_rss_items(root)
            format_kind = "rss2"
        else:
            raise ValueError(f"Unsupported XML root element <{root_name}> in {path}")

    effective_source_url = source_url_override.strip() or feed_url

    # Step 1 (mirrors FeedParser): filter to entries with a resolvable HTTP(S) web URL
    # BEFORE applying FeedRefreshService's items.prefix(15) slice.
    resolvable_pairs: list[tuple[RawFeedItem, str]] = []
    skipped_unresolvable = 0
    for item in raw_items:
        resolved = resolve_web_url(item.raw_url, base_url=effective_source_url)
        if resolved is None:
            skipped_unresolvable += 1
            continue
        resolvable_pairs.append((item, resolved))

    prefix_limit = max(1, max_items)
    sliced = resolvable_pairs[:prefix_limit]
    beyond = max(0, len(resolvable_pairs) - len(sliced))

    evaluated = [
        evaluate_feed_item(
            idx,
            item,
            resolved_url=resolved_url,
            feed_source_url=effective_source_url,
        )
        for idx, (item, resolved_url) in enumerate(sliced, start=1)
    ]

    inline_ge_200 = sum(1 for e in evaluated if e.verdict == "inline_adopted_ge_200")
    preview_risk = sum(
        1
        for e in evaluated
        if e.verdict == "inline_adopted_ge_200" and e.preview_truncation_warning
    )
    reddit_inline = sum(1 for e in evaluated if e.verdict == "reddit_inline_adopted")
    queued_web = sum(1 for e in evaluated if e.verdict == "queued_web_fetch")
    total_svgs = sum(e.inline_svg_count for e in evaluated)

    return FeedAuditReport(
        path=path,
        format_kind=format_kind,
        feed_title=feed_title,
        feed_source_url=effective_source_url,
        total_items_in_feed=len(raw_items),
        skipped_no_resolvable_web_url=skipped_unresolvable,
        valid_web_url_items=len(resolvable_pairs),
        evaluated_prefix_count=len(evaluated),
        beyond_prefix_skipped=beyond,
        inline_adopted_ge_200_count=inline_ge_200,
        inline_preview_risk_ge_200_count=preview_risk,
        reddit_inline_adopted_count=reddit_inline,
        queued_web_fetch_count=queued_web,
        items=evaluated,
        total_inline_svg_blocks=total_svgs,
    )


def report_to_dict(
    reports: Iterable[FeedAuditReport | OPMLAuditReport | HTMLDiscoveryReport],
    show_urls: bool = False,
) -> dict[str, object]:
    feeds_out: list[dict[str, object]] = []
    opmls_out: list[dict[str, object]] = []
    html_out: list[dict[str, object]] = []

    for rep in reports:
        if isinstance(rep, FeedAuditReport):
            entry: dict[str, object] = {
                "file": os.path.basename(rep.path),
                "format": rep.format_kind,
                "total_items_in_feed": rep.total_items_in_feed,
                "skipped_no_resolvable_web_url": rep.skipped_no_resolvable_web_url,
                "valid_web_url_items": rep.valid_web_url_items,
                "evaluated_prefix_count": rep.evaluated_prefix_count,
                "beyond_prefix_15_skipped": rep.beyond_prefix_skipped,
                "inline_adopted_ge_200": rep.inline_adopted_ge_200_count,
                "inline_preview_risk_ge_200": rep.inline_preview_risk_ge_200_count,
                "reddit_inline_adopted": rep.reddit_inline_adopted_count,
                "queued_web_fetch": rep.queued_web_fetch_count,
                "inline_svg_blocks": rep.total_inline_svg_blocks,
            }
            if show_urls:
                entry["feed_title"] = rep.feed_title
                entry["feed_source_url"] = rep.feed_source_url
                entry["items"] = [
                    {
                        "index": item.index_1based,
                        "raw_feed_index": item.raw_index_1based,
                        "title": item.title,
                        "url": item.url,
                        "stage1_source": item.stage1_source,
                        "translatable_prose_chars": item.translatable_prose_chars,
                        "inline_svg_count": item.inline_svg_count,
                        "verdict": item.verdict,
                        "preview_truncation_warning": item.preview_truncation_warning,
                        "reason": item.reason,
                    }
                    for item in rep.items
                ]
            else:
                entry["urls_redacted"] = True
            feeds_out.append(entry)
        elif isinstance(rep, HTMLDiscoveryReport):
            h_entry: dict[str, object] = {
                "file": os.path.basename(rep.path),
                "total_alternate_feed_tags": rep.total_alternate_feed_tags,
                "resolved_http_feeds": rep.resolved_http_feeds,
                "unique_http_feeds": rep.unique_http_feeds,
                "unresolved_relative_feeds": rep.unresolved_relative_feeds,
                "inline_svg_blocks": rep.inline_svg_blocks,
            }
            if show_urls:
                h_entry["page_title"] = rep.page_title
                h_entry["base_url"] = rep.base_url
                h_entry["discovered_feeds"] = [
                    {
                        "feed_type": d.feed_type,
                        "mime_type": d.mime_type,
                        "title": d.title,
                        "raw_href": d.raw_href,
                        "resolved_url": d.resolved_url,
                    }
                    for d in rep.discovered
                ]
            else:
                h_entry["urls_redacted"] = True
            html_out.append(h_entry)
        else:
            opml_entry: dict[str, object] = {
                "file": os.path.basename(rep.path),
                "total_feed_outlines": rep.total_feed_outlines,
                "valid_http_feeds": rep.valid_http_feeds,
                "unique_http_feeds": rep.unique_http_feeds,
                "duplicate_feeds": rep.duplicate_feeds,
                "skipped_non_http_or_empty": rep.skipped_non_http_or_empty,
                "reddit_feeds": rep.reddit_feeds,
                "newsletter_platform_feeds": rep.newsletter_platform_feeds,
            }
            if show_urls:
                opml_entry["feeds"] = [
                    {"title": t, "xml_url": u} for t, u in rep.feed_urls
                ]
            else:
                opml_entry["urls_redacted"] = True
            opmls_out.append(opml_entry)

    out: dict[str, object] = {
        "tool": "goread_feed_preflight_cli",
        "estimator_note": (
            "Python stdlib approximation of GoRead FeedParser.swift + "
            "FeedRefreshService.swift (filters resolvable HTTP(S) web URLs first, "
            "then inspects items.prefix(15); JSON Feed requires content_html for "
            "inline adoption; 200 translatable prose char threshold excluding "
            "<pre>/<table>/standalone <code> blocks). Plain-text or linkless entries "
            "may still conform to JSON Feed 1.1; preflight does not guarantee offline "
            "storage—confirm import and open in Airplane Mode before travel."
        ),
        "feeds": feeds_out,
        "opml_files": opmls_out,
    }
    if html_out:
        out["html_pages"] = html_out
    return out


def format_human_summary(
    reports: list[FeedAuditReport | OPMLAuditReport | HTMLDiscoveryReport],
    show_urls: bool = False,
) -> str:
    lines: list[str] = [
        "GoRead Local RSS / Atom / JSON Feed & OPML Offline Preflight",
        "  Rule model: filter resolvable HTTP(S) item URLs first -> first 15 items per refresh;",
        "  >= 200 translatable prose chars (JSON Feed requires content_html) adopts inline HTML;",
        "  < 200 prose chars or plain-text summary queues online web fetch.",
        "  Note: plain-text or linkless entries can still be valid JSON Feed 1.1 items. Preflight",
        "  does not guarantee offline storage—confirm import & check body in Airplane Mode first.",
        "  (URLs hidden by default; pass --show-urls to display.)",
        "",
    ]
    for rep in reports:
        base = os.path.basename(rep.path)
        if isinstance(rep, FeedAuditReport):
            lines.append(f"[Feed] {base} (format={rep.format_kind})")
            if show_urls and (rep.feed_title or rep.feed_source_url):
                lines.append(f"  feed: {rep.feed_title} | {rep.feed_source_url}")
            lines.append(
                f"  raw items: {rep.total_items_in_feed} "
                f"(skipped without resolvable HTTP(S) URL: {rep.skipped_no_resolvable_web_url}, "
                f"valid-URL items: {rep.valid_web_url_items}, "
                f"inspected prefix: {rep.evaluated_prefix_count}, "
                f"beyond-15 skipped: {rep.beyond_prefix_skipped})"
            )
            lines.append(
                f"  inline adopted (>=200 prose chars): {rep.inline_adopted_ge_200_count} "
                f"[preview-truncation warning: {rep.inline_preview_risk_ge_200_count}]"
            )
            if rep.reddit_inline_adopted_count:
                lines.append(
                    f"  Reddit inline adopted (prefersInlineContent): {rep.reddit_inline_adopted_count}"
                )
            lines.append(
                f"  queued online web fetch (<200 prose chars or summary-only): {rep.queued_web_fetch_count}"
            )
            if rep.skipped_no_resolvable_web_url > 0:
                lines.append(
                    "  -> Linkless/non-HTTP items skipped by FeedParser: verify imported list in GoRead "
                    "(pass --source-url if relative URLs lacked a feed base URL)."
                )
            if rep.queued_web_fetch_count > 0:
                lines.append(
                    "  -> Action before Airplane Mode: keep GoRead online briefly after Refresh so "
                    "queued web extractions finish, then open in Airplane Mode to verify."
                )
            if rep.inline_preview_risk_ge_200_count > 0:
                lines.append(
                    "  -> Truncation check: >=1 item >=200 chars contains teaser/paywall cues; verify "
                    "the ending paragraph in GoRead or save the web URL via Safari Share Sheet."
                )
            if show_urls:
                for item in rep.items:
                    flag = " [PREVIEW_RISK]" if item.preview_truncation_warning else ""
                    lines.append(
                        f"    #{item.index_1based:02d} (raw #{item.raw_index_1based:02d}) "
                        f"{item.verdict}{flag} "
                        f"({item.translatable_prose_chars} prose chars, {item.stage1_source}) "
                        f"| {item.title or '(untitled)'} | {item.url}"
                    )
            lines.append("")
        else:
            if isinstance(rep, HTMLDiscoveryReport):
                lines.append(f"[HTML Feed Autodiscovery] {base}")
                lines.append(
                    f"  <link rel=\"alternate\"> feed tags: {rep.total_alternate_feed_tags} "
                    f"| resolved HTTP(S): {rep.resolved_http_feeds} "
                    f"| unique: {rep.unique_http_feeds} "
                    f"| unresolved relative: {rep.unresolved_relative_feeds}"
                )
                if rep.unresolved_relative_feeds > 0:
                    lines.append(
                        "  -> Pass --source-url https://site.example to resolve relative feed hrefs."
                    )
                if show_urls:
                    for d in rep.discovered:
                        target = d.resolved_url or f"(unresolved relative: {d.raw_href})"
                        lines.append(
                            f"    - [{d.feed_type}] {d.title or '(untitled)'}: {target}"
                        )
                lines.append("")
                continue
            lines.append(f"[OPML] {base}")
            lines.append(
                f"  feed outlines: {rep.total_feed_outlines} | valid HTTP(S): {rep.valid_http_feeds} "
                f"| unique: {rep.unique_http_feeds} | duplicates: {rep.duplicate_feeds} "
                f"| skipped non-HTTP: {rep.skipped_non_http_or_empty}"
            )
            lines.append(
                f"  Reddit feeds: {rep.reddit_feeds} | Substack/Medium/Ghost/Beehiiv/Buttondown feeds: "
                f"{rep.newsletter_platform_feeds}"
            )
            if rep.newsletter_platform_feeds > 0:
                lines.append(
                    "  -> Note: newsletter feeds with >=200-char teasers will be adopted inline; "
                    "spot-check ending paragraphs in Airplane Mode before travel."
                )
            if show_urls:
                for title, xml_url in rep.feed_urls:
                    lines.append(f"    - {title or '(untitled)'}: {xml_url}")
            lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Offline preflight estimator for GoRead RSS/Atom/JSON Feed & OPML imports "
            "(zero network calls; URLs redacted by default)."
        )
    )
    parser.add_argument(
        "inputs",
        nargs="+",
        help="Path(s) to local RSS (.xml), Atom (.atom/.xml), JSON Feed (.json), OPML (.opml), or saved HTML (.html) files.",
    )
    parser.add_argument(
        "--opml-out",
        default="",
        help="Optional path to write deduplicated OPML 2.0 outlines discovered from input HTML/OPML/Feed files.",
    )
    parser.add_argument(
        "--max-items",
        type=int,
        default=DEFAULT_MAX_ITEMS,
        help=f"Maximum valid-URL items inspected per feed in feed order (GoRead default: {DEFAULT_MAX_ITEMS}).",
    )
    parser.add_argument(
        "--source-url",
        default="",
        help="Optional feed source URL (used to resolve relative item URLs and detect Reddit hosts when absent from file).",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Output structured JSON report instead of human-readable text.",
    )
    parser.add_argument(
        "--stats",
        action="store_true",
        help="Print aggregate privacy-safe counts only (default behavior unless --show-urls is set).",
    )
    parser.add_argument(
        "--show-urls",
        action="store_true",
        help="Explicitly include raw feed/item titles and URLs in output for local debugging.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    reports: list[FeedAuditReport | OPMLAuditReport | HTMLDiscoveryReport] = []
    for path in args.inputs:
        if not os.path.isfile(path):
            print(f"error: file not found: {path}", file=sys.stderr)
            return 2
        try:
            rep = audit_file(
                path,
                max_items=args.max_items,
                source_url_override=args.source_url,
            )
        except (ET.ParseError, ValueError, OSError) as exc:
            print(f"error: failed to parse {path}: {exc}", file=sys.stderr)
            return 2
        reports.append(rep)

    if args.opml_out:
        opml_xml = build_discovered_opml(reports)
        with open(args.opml_out, "w", encoding="utf-8") as fh:
            fh.write(opml_xml)

    if args.json:
        payload = report_to_dict(reports, show_urls=args.show_urls)
        sys.stdout.write(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
    else:
        sys.stdout.write(format_human_summary(reports, show_urls=args.show_urls))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
