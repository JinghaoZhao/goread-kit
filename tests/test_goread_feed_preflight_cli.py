#!/usr/bin/env python3
"""Offline synthetic unit tests for scripts/goread_feed_preflight_cli.py.

Synthetic fixtures only — verifies CLI logic against GoRead's FeedParser.swift
and FeedRefreshService.swift rules and never counts as real user adoption.
"""

from __future__ import annotations
import sys as _sys, pathlib as _pl; _sys.path.insert(0, str(_pl.Path(__file__).resolve().parent.parent / "cli"))

import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import goread_feed_preflight_cli as preflight  # noqa: E402


class TestGoReadFeedPreflightCLI(unittest.TestCase):
    def test_stage1_and_stage2_code_heavy_vs_full_prose_rss(self) -> None:
        long_prose = (
            "<p>Swift structured concurrency guarantees that child tasks respect "
            "cooperative cancellation boundaries when reading network streams on iOS. "
            "However, an unstructured task detached from the actor hierarchy continues "
            "executing unless it explicitly inspects Task.isCancelled before committing "
            "parsed article blocks to local SQLite storage.</p>"
        )
        # Item 2: massive <pre><code> block (>400 chars) + tiny 55-char prose intro (<200 prose chars)
        code_heavy_html = (
            "<p>Quick snippet showing the URLSession configuration:</p>"
            "<pre><code>"
            + ("let session = URLSession(configuration: .ephemeral)\n" * 12)
            + "</code></pre>"
            "<table><tr><td>Header A</td><td>" + ("cell value " * 25) + "</td></tr></table>"
        )
        # Item 3: plain text <description> without HTML tags and <200 chars -> Stage 1 nil
        short_plain_desc = "Short plain-text summary with no HTML tags under two hundred chars."

        rss_xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:content="http://purl.org/rss/1.0/modules/content/">
  <channel>
    <title>Synthetic Swift Engineering Feed</title>
    <link>https://example.org/blog</link>
    <item>
      <title>Full Prose Essay</title>
      <link>https://example.org/blog/full-prose</link>
      <content:encoded><![CDATA[{long_prose}]]></content:encoded>
    </item>
    <item>
      <title>Code Heavy Snippet</title>
      <link>https://example.org/blog/code-heavy</link>
      <content:encoded><![CDATA[{code_heavy_html}]]></content:encoded>
    </item>
    <item>
      <title>Short Plain Summary</title>
      <link>https://example.org/blog/short-plain</link>
      <description>{short_plain_desc}</description>
    </item>
  </channel>
</rss>
"""
        with tempfile.TemporaryDirectory() as tmpdir:
            feed_path = os.path.join(tmpdir, "sample.xml")
            with open(feed_path, "w", encoding="utf-8") as fh:
                fh.write(rss_xml)

            rep = preflight.audit_file(feed_path)
            self.assertIsInstance(rep, preflight.FeedAuditReport)
            assert isinstance(rep, preflight.FeedAuditReport)
            self.assertEqual(rep.format_kind, "rss2")
            self.assertEqual(rep.total_items_in_feed, 3)
            self.assertEqual(rep.inline_adopted_ge_200_count, 1)
            self.assertEqual(rep.queued_web_fetch_count, 2)

            self.assertEqual(rep.items[0].verdict, "inline_adopted_ge_200")
            self.assertFalse(rep.items[0].preview_truncation_warning)
            # Item 2 had >600 raw HTML chars, but <200 translatable prose chars once <pre>/<table> stripped!
            self.assertEqual(rep.items[1].verdict, "queued_web_fetch")
            self.assertLess(rep.items[1].translatable_prose_chars, 200)
            self.assertGreater(rep.items[1].translatable_prose_chars, 20)
            # Item 3 rejected at Stage 1
            self.assertEqual(rep.items[2].stage1_source, "none")
            self.assertEqual(rep.items[2].verdict, "queued_web_fetch")

    def test_inline_code_preserved_while_standalone_code_block_excluded(self) -> None:
        prose_with_inline_code = (
            "<p>When <code>TranslationSession.prepareTranslation()</code> returns on iOS, "
            "the language pack download triggered by the system sheet can still be running "
            "in the background, so callers should re-check <code>LanguageAvailability</code> "
            "until the status transitions from <code>.supported</code> to <code>.installed</code>.</p>"
            "<p><code>let ignoredStandaloneBlock = true</code></p>"
        )
        prose, blocks = preflight.extract_translatable_prose(prose_with_inline_code)
        self.assertEqual(len(blocks), 1)
        self.assertIn("TranslationSession.prepareTranslation()", prose)
        self.assertNotIn("ignoredStandaloneBlock", prose)
        self.assertGreaterEqual(len(prose), 200)

    def test_substack_preview_truncation_warning_above_200_chars(self) -> None:
        teaser_html = (
            "<p>Most semiconductor capex forecasts assume linear wafer demand across trailing "
            "nodes, yet equipment lead times tell a very different story once packaging bottlenecks "
            "enter the quarterly model for hyperscale inference clusters.</p>"
            "<p>This post is for paid subscribers. Subscribe to continue reading.</p>"
        )
        atom_xml = f"""<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>Synthetic Newsletter</title>
  <link rel="self" href="https://example.substack.com/feed"/>
  <entry>
    <title>Paid Teaser Issue</title>
    <link rel="alternate" href="https://example.substack.com/p/paid-teaser"/>
    <content type="html"><![CDATA[{teaser_html}]]></content>
  </entry>
</feed>
"""
        with tempfile.TemporaryDirectory() as tmpdir:
            atom_path = os.path.join(tmpdir, "newsletter.atom")
            with open(atom_path, "w", encoding="utf-8") as fh:
                fh.write(atom_xml)
            rep = preflight.audit_file(atom_path)
            assert isinstance(rep, preflight.FeedAuditReport)
            self.assertEqual(rep.format_kind, "atom")
            self.assertEqual(rep.inline_adopted_ge_200_count, 1)
            self.assertEqual(rep.inline_preview_risk_ge_200_count, 1)
            self.assertTrue(rep.items[0].preview_truncation_warning)

    def test_reddit_prefers_inline_below_200_chars_and_prefix_15_cap(self) -> None:
        entries = []
        for i in range(1, 19):
            entries.append(
                {
                    "id": str(i),
                    "title": f"Reddit Thread {i}",
                    "url": f"https://www.reddit.com/r/swift/comments/abc{i}/thread/",
                    "content_html": "<p>Short 60-char self-post question on SwiftUI gesture state.</p>",
                }
            )
        json_feed = {
            "version": "https://jsonfeed.org/version/1.1",
            "title": "r/swift synthetic",
            "feed_url": "https://www.reddit.com/r/swift/.json",
            "items": entries,
        }
        with tempfile.TemporaryDirectory() as tmpdir:
            jf_path = os.path.join(tmpdir, "reddit.json")
            with open(jf_path, "w", encoding="utf-8") as fh:
                json.dump(json_feed, fh)
            rep = preflight.audit_file(jf_path)
            assert isinstance(rep, preflight.FeedAuditReport)
            self.assertEqual(rep.total_items_in_feed, 18)
            self.assertEqual(rep.evaluated_prefix_count, 15)
            self.assertEqual(rep.beyond_prefix_skipped, 3)
            self.assertEqual(rep.reddit_inline_adopted_count, 15)
            self.assertEqual(rep.queued_web_fetch_count, 0)

    def test_opml_audit_and_default_privacy_url_redaction(self) -> None:
        opml_xml = """<?xml version="1.0" encoding="UTF-8"?>
<opml version="2.0">
  <head><title>Subscriptions</title></head>
  <body>
    <outline text="iOS Engineering">
      <outline type="rss" text="Secret Internal Blog" xmlUrl="https://private.example.com/feed.xml"/>
      <outline type="rss" text="Duplicate Trailing Slash" xmlUrl="https://private.example.com/feed.xml/"/>
      <outline type="rss" text="Substack Author" xmlUrl="https://author.substack.com/feed"/>
      <outline type="rss" text="Reddit iOS" xmlUrl="https://old.reddit.com/r/iOSProgramming/.rss"/>
      <outline type="rss" text="Broken Scheme" xmlUrl="feed://legacy.example.com/rss"/>
    </outline>
  </body>
</opml>
"""
        with tempfile.TemporaryDirectory() as tmpdir:
            opml_path = os.path.join(tmpdir, "subs.opml")
            with open(opml_path, "w", encoding="utf-8") as fh:
                fh.write(opml_xml)

            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = preflight.main(["--json", opml_path])
            self.assertEqual(rc, 0)
            raw_out = buf.getvalue()
            # Default output MUST NOT leak private URLs or feed titles
            self.assertNotIn("private.example.com", raw_out)
            self.assertNotIn("Secret Internal Blog", raw_out)
            parsed = json.loads(raw_out)
            opml_summary = parsed["opml_files"][0]
            self.assertEqual(opml_summary["total_feed_outlines"], 5)
            self.assertEqual(opml_summary["valid_http_feeds"], 4)
            self.assertEqual(opml_summary["unique_http_feeds"], 3)
            self.assertEqual(opml_summary["duplicate_feeds"], 1)
            self.assertEqual(opml_summary["skipped_non_http_or_empty"], 1)
            self.assertEqual(opml_summary["reddit_feeds"], 1)
            self.assertEqual(opml_summary["newsletter_platform_feeds"], 1)
            self.assertTrue(opml_summary["urls_redacted"])

    def test_json_feed_grpl_20261223_03_g_content_html_only_and_url_filter_before_prefix_15(
        self,
    ) -> None:
        body_309 = "A" * 309
        html_309 = f"<p>{'B' * 309}</p>"
        # Matrix of 3 items from GRPL-20261223-03-G:
        # 1) valid url + 309-char content_text (no content_html) -> summary fallback only -> queued_web_fetch
        # 2) valid url + 309-char content_html -> inline_adopted_ge_200
        # 3) no url and no external_url + 309-char content_html -> skipped by FeedParser before prefix(15)
        three_case_feed = {
            "version": "https://jsonfeed.org/version/1.1",
            "title": "Synthetic JSON Feed Matrix",
            "home_page_url": "https://example.org",
            "items": [
                {"id": "plain-with-url", "url": "https://example.org/1", "content_text": body_309},
                {"id": "html-with-url", "url": "https://example.org/2", "content_html": html_309},
                {"id": "html-no-url", "content_html": html_309},
            ],
        }
        with tempfile.TemporaryDirectory() as tmpdir:
            jf3_path = os.path.join(tmpdir, "matrix.json")
            with open(jf3_path, "w", encoding="utf-8") as fh:
                json.dump(three_case_feed, fh)
            rep3 = preflight.audit_file(jf3_path)
            assert isinstance(rep3, preflight.FeedAuditReport)
            self.assertEqual(rep3.total_items_in_feed, 3)
            self.assertEqual(rep3.skipped_no_resolvable_web_url, 1)
            self.assertEqual(rep3.valid_web_url_items, 2)
            self.assertEqual(rep3.evaluated_prefix_count, 2)
            self.assertEqual(rep3.inline_adopted_ge_200_count, 1)
            self.assertEqual(rep3.queued_web_fetch_count, 1)
            self.assertEqual(rep3.items[0].verdict, "queued_web_fetch")
            self.assertEqual(
                rep3.items[0].reason,
                "json_feed_no_content_html_plain_text_is_summary_only",
            )
            self.assertEqual(rep3.items[1].verdict, "inline_adopted_ge_200")

            # 16-item JSON Feed where item #1 has no URL and items #2..#16 have valid URLs:
            # Must filter valid URLs FIRST so items #2..#16 (all 15) are inspected!
            sixteen_items = [{"id": "item-1-no-url", "content_html": html_309}] + [
                {
                    "id": f"item-{idx}",
                    "url": f"https://example.org/post-{idx}",
                    "content_html": html_309,
                }
                for idx in range(2, 17)
            ]
            jf16_path = os.path.join(tmpdir, "sixteen.json")
            with open(jf16_path, "w", encoding="utf-8") as fh:
                json.dump(
                    {
                        "version": "https://jsonfeed.org/version/1.1",
                        "title": "16-Item Order Check",
                        "items": sixteen_items,
                    },
                    fh,
                )
            rep16 = preflight.audit_file(jf16_path)
            assert isinstance(rep16, preflight.FeedAuditReport)
            self.assertEqual(rep16.total_items_in_feed, 16)
            self.assertEqual(rep16.skipped_no_resolvable_web_url, 1)
            self.assertEqual(rep16.valid_web_url_items, 15)
            self.assertEqual(rep16.evaluated_prefix_count, 15)
            self.assertEqual(rep16.beyond_prefix_skipped, 0)
            self.assertEqual(rep16.items[0].raw_index_1based, 2)
            self.assertEqual(rep16.items[-1].raw_index_1based, 16)
            self.assertEqual(rep16.inline_adopted_ge_200_count, 15)

    def test_html_feed_autodiscovery_and_opml_export(self) -> None:
        html_doc = """<!doctype html>
<html>
<head>
  <title>Dynomight &amp; Friends</title>
  <link rel="alternate" type="application/rss+xml" title="Main RSS" href="/feed.xml">
  <link rel="alternate" type="application/feed+json" href="https://dynomight.net/feed.json">
  <link rel="alternate" type="application/json" href="https://dynomight.net/wp-json/wp/v2/posts/1">
  <link rel="alternate" type="application/json+oembed" href="https://dynomight.net/oembed?url=x">
</head>
<body><p>Hello RSS</p></body>
</html>"""
        with tempfile.TemporaryDirectory() as tmp:
            html_path = os.path.join(tmp, "blog.html")
            opml_out = os.path.join(tmp, "discovered.opml")
            with open(html_path, "w", encoding="utf-8") as fh:
                fh.write(html_doc)

            # Without --source-url, relative /feed.xml is flagged as unresolved
            rep_no_base = preflight.audit_file(html_path)
            assert isinstance(rep_no_base, preflight.HTMLDiscoveryReport)
            self.assertEqual(rep_no_base.total_alternate_feed_tags, 2)
            self.assertEqual(rep_no_base.unresolved_relative_feeds, 1)
            self.assertEqual(rep_no_base.unique_http_feeds, 1)

            # Default JSON report redacts URLs
            redacted = preflight.report_to_dict([rep_no_base], show_urls=False)
            self.assertTrue(redacted["html_pages"][0]["urls_redacted"])

            # With --source-url and --opml-out via CLI main()
            rc = preflight.main(
                [html_path, "--source-url", "https://dynomight.net/feed-readers/", "--opml-out", opml_out, "--json", "--show-urls"]
            )
            self.assertEqual(rc, 0)
            with open(opml_out, "r", encoding="utf-8") as fh:
                opml_xml = fh.read()
            self.assertIn("https://dynomight.net/feed.xml", opml_xml)
            self.assertIn("https://dynomight.net/feed.json", opml_xml)
            self.assertNotIn("wp-json", opml_xml)

    def test_inline_svg_diagram_counting_in_rss_and_html(self) -> None:
        svg_article = (
            "<p>" + ("Architecture prose explaining vector diagrams offline in GoRead 1.2. " * 5) + "</p>"
            '<svg viewBox="0 0 200 80"><g><svg width="20" height="20"></svg></g></svg>'
            '<svg viewBox="0 0 120 40"><rect width="100" height="20"/></svg>'
            "<script>const fake = '<svg></svg>';</script>"
        )
        rss_xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:content="http://purl.org/rss/1.0/modules/content/">
  <channel>
    <title>SVG Diagram Engineering Blog</title>
    <link>https://example.org</link>
    <item>
      <title>Vector Diagrams Offline</title>
      <link>https://example.org/svg-post</link>
      <content:encoded><![CDATA[{svg_article}]]></content:encoded>
    </item>
  </channel>
</rss>"""
        html_doc = f"""<!doctype html><html><head><title>SVG Blog</title>
<link rel="alternate" type="application/rss+xml" href="https://example.org/feed.xml">
</head><body>{svg_article}</body></html>"""
        with tempfile.TemporaryDirectory() as tmp:
            rss_p = os.path.join(tmp, "svg.xml")
            html_p = os.path.join(tmp, "svg.html")
            with open(rss_p, "w", encoding="utf-8") as fh:
                fh.write(rss_xml)
            with open(html_p, "w", encoding="utf-8") as fh:
                fh.write(html_doc)

            feed_rep = preflight.audit_file(rss_p)
            assert isinstance(feed_rep, preflight.FeedAuditReport)
            self.assertEqual(feed_rep.total_inline_svg_blocks, 2)
            self.assertEqual(feed_rep.items[0].inline_svg_count, 2)
            self.assertEqual(feed_rep.items[0].verdict, "inline_adopted_ge_200")

            html_rep = preflight.audit_file(html_p)
            assert isinstance(html_rep, preflight.HTMLDiscoveryReport)
            self.assertEqual(html_rep.inline_svg_blocks, 2)
            as_dict = preflight.report_to_dict([feed_rep, html_rep], show_urls=True)
            self.assertEqual(as_dict["feeds"][0]["inline_svg_blocks"], 2)
            self.assertEqual(as_dict["feeds"][0]["items"][0]["inline_svg_count"], 2)
            self.assertEqual(as_dict["html_pages"][0]["inline_svg_blocks"], 2)


if __name__ == "__main__":
    unittest.main()
