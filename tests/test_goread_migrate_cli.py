#!/usr/bin/env python3
"""Synthetic unit tests for goread_migrate_cli.py (no real user exports touched)."""

from __future__ import annotations
import sys as _sys, pathlib as _pl; _sys.path.insert(0, str(_pl.Path(__file__).resolve().parent.parent / "cli"))

import datetime
import os
import sys
import unittest
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from goread_migrate_cli import (
    CandidateFeed,
    SavedEntry,
    build_markdown_reading_list,
    build_opml,
    build_stats_summary,
    canonicalize_web_url,
    load_export_text,
    process_migration,
)


class GoReadMigrateCliTests(unittest.TestCase):
    def test_url_canonicalization_matches_swift_urlvalidation(self) -> None:
        # Strips 22 tracking params, default :443 port, uppercase ASCII host, and plain #anchor
        raw = (
            "HTTPS://Notes.Substack.COM:443/p/swift-concurrency"
            "?UTM_Source=twitter&keep=1&fbclid=abc123&ref_src=twsrc#section-2"
        )
        self.assertEqual(
            canonicalize_web_url(raw),
            "https://notes.substack.com/p/swift-concurrency?keep=1",
        )
        # Preserves SPA hash routes starting with #/ or #!
        self.assertEqual(
            canonicalize_web_url("https://example.com/app#/articles/42"),
            "https://example.com/app#/articles/42",
        )
        self.assertEqual(
            canonicalize_web_url("http://example.com:80/read#!post-1"),
            "http://example.com/read#!post-1",
        )
        # Preserves raw percent-encoding on untouched query parameters (Swift percentEncodedQueryItems parity)
        self.assertEqual(
            canonicalize_web_url("https://example.com/search?q=Swift%206.2&utm_medium=email"),
            "https://example.com/search?q=Swift%206.2",
        )
        # Rejects non-http(s) schemes
        self.assertIsNone(canonicalize_web_url("javascript:alert(1)"))
        self.assertIsNone(canonicalize_web_url("file:///etc/passwd"))
        self.assertIsNone(canonicalize_web_url("mailto:test@example.com"))

    def test_instapaper_and_pocket_csv_unread_filtering_and_feed_inference(self) -> None:
        instapaper_csv = (
            "URL,Title,Selection,Folder,Timestamp\n"
            "https://alpha.substack.com/p/post-1?utm_source=substack,Post 1,,Unread,1700000100\n"
            "https://alpha.substack.com/p/post-2,Post 2,,Archive,1700000900\n"
            "https://open.substack.com/pub/alpha/p/post-1,Duplicate URL? No different path,,Unread,1700000200\n"
            "https://alpha.substack.com/p/post-1?fbclid=zzz,Exact Duplicate Post 1,,Unread,1700000050\n"
            "https://medium.com/@swiftdev/uitextview-links-123,UITextView Links,,Unread,1700000300\n"
        )
        res = process_migration(instapaper_csv, fmt="auto", include_archived=False, limit=2)
        self.assertEqual(res["detected_format"], "instapaper_csv")
        # 3 unique unread entries (post-2 is Archive; post-1 with fbclid deduplicates)
        self.assertEqual(res["unique_eligible_unread"], 3)
        # Sorted newest-first and capped at limit=2
        self.assertEqual(
            [e.url for e in res["selected_entries"]],
            [
                "https://medium.com/@swiftdev/uitextview-links-123",
                "https://open.substack.com/pub/alpha/p/post-1",
            ],
        )
        # Candidate feeds inferred across all 4 unique valid URLs (alpha substack = 3, @swiftdev = 1)
        feeds = res["candidate_inferred_feeds"]
        self.assertEqual(len(feeds), 2)
        self.assertEqual(feeds[0].feed_url, "https://alpha.substack.com/feed")
        self.assertEqual(feeds[0].saved_article_count, 3)
        self.assertEqual(feeds[1].feed_url, "https://medium.com/feed/@swiftdev")

    def test_pocket_html_and_readwise_csv_wrappers(self) -> None:
        pocket_html = (
            "<!DOCTYPE html><html><body>"
            "<h1>Unread</h1><ul>"
            '<li><a href="https://example.org/essay-new?utm_campaign=wk" time_added="1700000500">New</a></li>'
            '<li><a href="https://example.org/essay-old" time_added="1700000100">Old</a></li>'
            "</ul>"
            "<h1>Read Archive</h1><ul>"
            '<li><a href="https://example.org/already-read" time_added="1700000999">Read</a></li>'
            "</ul></body></html>"
        )
        r_html = process_migration(pocket_html, fmt="auto", include_archived=False, limit=10)
        self.assertEqual(r_html["detected_format"], "pocket_html")
        self.assertEqual(
            [e.url for e in r_html["selected_entries"]],
            ["https://example.org/essay-new", "https://example.org/essay-old"],
        )

        readwise_csv = (
            "Title,URL,Source URL,Location,Saved Date\n"
            "Wrapped Essay,https://readwise.io/reader/shared/abc,https://blog.example.com/post?gclid=1,later,2026-12-01T10:00:00Z\n"
            "Archived Item,https://readwise.io/reader/shared/def,https://blog.example.com/old,archive,2026-12-02T10:00:00Z\n"
            "Internal Mail,https://readwise.io/reader/document/xyz,mailto:news@example.com,new,2026-12-03T10:00:00Z\n"
        )
        r_rw = process_migration(readwise_csv, fmt="auto", include_archived=False, limit=10)
        self.assertEqual(r_rw["detected_format"], "readwise_csv")
        self.assertEqual([e.url for e in r_rw["selected_entries"]], ["https://blog.example.com/post"])

    def test_opml_output_is_well_formed_xml_with_escaped_entities(self) -> None:
        feeds = [
            CandidateFeed(
                title="R&D 'Notes' \"Weekly\"",
                feed_url="https://rdnotes.substack.com/feed",
                site_url="https://rdnotes.substack.com",
                saved_article_count=4,
            )
        ]
        xml_text = build_opml(
            feeds, now=datetime.datetime(2026, 12, 22, 10, 0, tzinfo=datetime.timezone.utc)
        )
        self.assertIn("&amp;", xml_text)
        self.assertIn("&apos;", xml_text)
        root = ET.fromstring(xml_text)
        self.assertEqual(root.tag, "opml")
        outlines = root.findall("./body/outline")
        self.assertEqual(len(outlines), 1)
        self.assertEqual(outlines[0].attrib["xmlUrl"], "https://rdnotes.substack.com/feed")
        self.assertEqual(outlines[0].attrib["htmlUrl"], "https://rdnotes.substack.com")

    def test_utf8_bom_pocket_csv_is_parsed_cleanly(self) -> None:
        bom_pocket_csv = (
            "\ufefftitle,url,time_added,tags,status\n"
            "Unread Essay,https://example.com/a?utm_source=pocket,1700000200,ios,unread\n"
            "Archived Essay,https://example.com/b,1700000900,ios,archive\n"
        )
        res = process_migration(bom_pocket_csv, fmt="auto", include_archived=False, limit=10)
        self.assertEqual(res["detected_format"], "pocket_csv")
        self.assertEqual([e.url for e in res["selected_entries"]], ["https://example.com/a"])

    def test_instapaper_private_custom_folders_undated_order_and_redacted_stats(self) -> None:
        # Custom folder "Work" + "Unread" both kept; "Archive" & "instapaper-private://" skipped
        csv_text = (
            "URL,Title,Selection,Folder,Timestamp\n"
            "instapaper-private://12345,Emailed Note,,Unread,1700000999\n"
            "https://example.com/work-doc,Work Doc,,Work,1700000200\n"
            "https://example.com/unread-doc,Unread Doc,,Unread,1700000100\n"
            "https://example.com/arch-doc,Archived Doc,,Archive,1700000800\n"
        )
        res = process_migration(csv_text, fmt="instapaper_csv", include_archived=False, limit=10)
        self.assertEqual(res["skipped_non_http_rows"], 1)
        self.assertEqual(
            [e.url for e in res["selected_entries"]],
            ["https://example.com/work-doc", "https://example.com/unread-doc"],
        )
        # Default stats omit raw URLs for zero-PII hygiene
        redacted = build_stats_summary(res, show_urls=False)
        self.assertNotIn("selected_urls", redacted)
        self.assertNotIn("candidate_inferred_feeds", redacted)
        self.assertEqual(redacted["skipped_non_http_rows"], 1)

        # Undated HTML bookmarks preserve original file order
        undated_html = (
            "<!DOCTYPE NETSCAPE-Bookmark-file-1><DL><p>"
            '<DT><A HREF="https://example.com/first">First</A>'
            '<DT><A HREF="https://example.com/second">Second</A>'
            "</DL><p>"
        )
        r_bm = process_migration(undated_html, fmt="auto", include_archived=False, limit=10)
        self.assertEqual(r_bm["detected_format"], "bookmarks_html")
        self.assertEqual(
            [e.url for e in r_bm["selected_entries"]],
            ["https://example.com/first", "https://example.com/second"],
        )

    def test_markdown_reading_list_escapes_brackets_and_formats_dates(self) -> None:
        entries = [
            SavedEntry(
                url="https://www.example.com/essay-1",
                title="[Draft] Why Local-First\nWins",
                is_archived=False,
                timestamp=1700000000,
                order_index=0,
            ),
            SavedEntry(
                url="https://alpha.substack.com/p/untitled",
                title="",
                is_archived=False,
                timestamp=0,
                order_index=1,
            ),
        ]
        md = build_markdown_reading_list(
            entries,
            detected_format="pocket_html",
            now=datetime.datetime(2026, 12, 27, 18, 0, tzinfo=datetime.timezone.utc),
        )
        self.assertIn("source_format: pocket_html", md)
        self.assertIn("item_count: 2", md)
        self.assertIn(
            r"- [ ] [\[Draft\] Why Local-First Wins](https://www.example.com/essay-1) (example.com · 2023-11-14)",
            md,
        )
        self.assertIn(
            "- [ ] [alpha.substack.com](https://alpha.substack.com/p/untitled) (alpha.substack.com)",
            md,
        )

    def test_omnivore_json_zip_and_raindrop_csv_exports(self) -> None:
        import json as _json
        import tempfile
        import zipfile

        omnivore_batch_1 = _json.dumps(
            [
                {
                    "id": "om-1",
                    "slug": "omnivore-tts-essay",
                    "title": "Why Local Bilingual Audio Beats Cloud Lock-In",
                    "url": "https://omnivore.app/me/omnivore-tts-essay",
                    "originalArticleUrl": "https://notes.substack.com/p/bilingual-audio?utm_source=omnivore",
                    "state": "Active",
                    "savedAt": "2024-10-28T14:20:00.000Z",
                    "labels": ["Substack", "TTS"],
                },
                {
                    "id": "om-2",
                    "slug": "archived-item",
                    "title": "Old Archived Item",
                    "url": "https://example.com/old-archived",
                    "state": "Archived",
                    "savedAt": "2024-10-29T09:00:00.000Z",
                    "labels": [],
                },
            ]
        )
        omnivore_batch_2 = _json.dumps(
            [
                {
                    "id": "om-3",
                    "slug": "no-url-newsletter",
                    "title": "Emailed Newsletter Without Web URL",
                    "url": "https://omnivore.app/no_url?q=123",
                    "state": "Active",
                    "savedAt": "2024-10-30T10:00:00.000Z",
                },
                {
                    "id": "om-4",
                    "slug": "newer-essay",
                    "title": "Core ML Neural Speech on iPhone",
                    "url": "https://blog.example.org/coreml-tts?fbclid=abc",
                    "state": "Active",
                    "savedAt": "2024-10-30T12:00:00.000Z",
                    "labels": [{"name": "iOS"}],
                },
            ]
        )

        r_json = process_migration(omnivore_batch_1, fmt="auto", include_archived=False, limit=10)
        self.assertEqual(r_json["detected_format"], "omnivore_json")
        self.assertEqual(
            [e.url for e in r_json["selected_entries"]],
            ["https://notes.substack.com/p/bilingual-audio"],
        )

        with tempfile.TemporaryDirectory() as tmpdir:
            zip_path = os.path.join(tmpdir, "omnivore_export.zip")
            with zipfile.ZipFile(zip_path, "w") as zf:
                zf.writestr("metadata_0_to_20.json", omnivore_batch_1)
                zf.writestr("metadata_20_to_40.json", omnivore_batch_2)
                zf.writestr("content/om-1.html", "<p>body</p>")
            merged_text, forced_fmt = load_export_text(zip_path)
            self.assertEqual(forced_fmt, "omnivore_json")
            r_zip = process_migration(merged_text, fmt=forced_fmt or "auto", include_archived=False, limit=10)
            self.assertEqual(r_zip["skipped_non_http_rows"], 1)
            self.assertEqual(
                [e.url for e in r_zip["selected_entries"]],
                [
                    "https://blog.example.org/coreml-tts",
                    "https://notes.substack.com/p/bilingual-audio",
                ],
            )
            self.assertEqual(r_zip["candidate_inferred_feeds"][0].feed_url, "https://notes.substack.com/feed")

        raindrop_csv = (
            "id,title,note,excerpt,url,folder,tags,created,cover,highlights,favorite\n"
            '1,"Compilers, Part 1: SSA",,Intro,https://compiler.substack.com/p/ssa?utm_medium=web,Reading/Compilers,"plt, ssa",2026-12-10T08:00:00Z,,,false\n'
            '2,"Archived Bookmark",,,https://example.com/done,Reading/Archive,,2026-12-15T08:00:00Z,,,false\n'
            '3,"Newer Systems Essay",,,https://systems.example.org/io?gclid=99,Unsorted,"systems",2026-12-20T08:00:00Z,,,true\n'
        )
        r_rd = process_migration(raindrop_csv, fmt="auto", include_archived=False, limit=10)
        self.assertEqual(r_rd["detected_format"], "raindrop_csv")
        self.assertEqual(
            [e.url for e in r_rd["selected_entries"]],
            [
                "https://systems.example.org/io",
                "https://compiler.substack.com/p/ssa",
            ],
        )
        self.assertEqual(r_rd["selected_entries"][1].title, "Compilers, Part 1: SSA")

    def test_goodlinks_json_wallabag_json_and_safari_reading_list_plist(self) -> None:
        import datetime as _dt
        import json as _json
        import os
        import plistlib as _plistlib
        import tempfile

        goodlinks_payload = _json.dumps(
            [
                {
                    "id": "gl-1",
                    "url": "https://stratechery.substack.com/p/inference-margins?utm_source=goodlinks",
                    "title": "Inference Margins in 2027",
                    "addedAt": 1766952000.75,
                    "readAt": 0,
                    "starred": True,
                },
                {
                    "id": "gl-2",
                    "url": "https://example.com/already-read-gl",
                    "title": "Already Read in GoodLinks",
                    "addedAt": 1766960000.0,
                    "readAt": 1766963600.25,
                },
                {
                    "id": "gl-3",
                    "url": "https://simonwillison.net/2026/Dec/29/verification/?fbclid=xyz",
                    "title": "Agent Verification Loops",
                    "addedAt": 1766970000.0,
                    "readAt": None,
                },
            ]
        )
        r_gl = process_migration(goodlinks_payload, fmt="auto", include_archived=False, limit=10)
        self.assertEqual(r_gl["detected_format"], "goodlinks_json")
        self.assertEqual(
            [e.url for e in r_gl["selected_entries"]],
            [
                "https://simonwillison.net/2026/Dec/29/verification/",
                "https://stratechery.substack.com/p/inference-margins",
            ],
        )
        self.assertEqual(
            r_gl["candidate_inferred_feeds"][0].feed_url,
            "https://stratechery.substack.com/feed",
        )

        wallabag_payload = _json.dumps(
            [
                {
                    "url": "https://dynomight.net/feed-readers/?utm_medium=wallabag",
                    "title": "Why people don't use RSS readers",
                    "is_archived": 0,
                    "is_starred": 1,
                    "created_at": "2026-12-28T11:20:00+0000",
                },
                {
                    "url": "https://example.com/wallabag-done",
                    "title": "Archived Wallabag Item",
                    "is_archived": 1,
                    "is_starred": 0,
                    "created_at": "2026-12-29T09:00:00+0000",
                },
            ]
        )
        r_wb = process_migration(wallabag_payload, fmt="auto", include_archived=False, limit=10)
        self.assertEqual(r_wb["detected_format"], "wallabag_json")
        self.assertEqual(
            [e.url for e in r_wb["selected_entries"]],
            ["https://dynomight.net/feed-readers/"],
        )

        safari_tree = {
            "WebBookmarkFileVersion": 1,
            "WebBookmarkType": "WebBookmarkTypeList",
            "Children": [
                {
                    "Title": "BookmarksBar",
                    "WebBookmarkType": "WebBookmarkTypeList",
                    "Children": [
                        {
                            "URLString": "https://news.ycombinator.com/",
                            "WebBookmarkType": "WebBookmarkTypeLeaf",
                            "URIDictionary": {"title": "Hacker News Bar"},
                        }
                    ],
                },
                {
                    "Title": "com.apple.ReadingList",
                    "WebBookmarkType": "WebBookmarkTypeList",
                    "Children": [
                        {
                            "URLString": "https://notes.substack.com/p/airplane-bilingual?utm_source=safari",
                            "WebBookmarkType": "WebBookmarkTypeLeaf",
                            "URIDictionary": {"title": "Airplane Bilingual Reading"},
                            "ReadingList": {
                                "DateAdded": _dt.datetime(2026, 12, 27, 15, 0)
                            },
                        },
                        {
                            "URLString": "https://example.com/already-viewed-rl",
                            "WebBookmarkType": "WebBookmarkTypeLeaf",
                            "URIDictionary": {"title": "Viewed Safari Item"},
                            "ReadingList": {
                                "DateAdded": _dt.datetime(2026, 12, 28, 10, 0),
                                "DateLastViewed": _dt.datetime(2026, 12, 28, 12, 0),
                            },
                        },
                        {
                            "URLString": "https://blog.example.org/freshest-unread?gclid=123",
                            "WebBookmarkType": "WebBookmarkTypeLeaf",
                            "URIDictionary": {"title": "Freshest Unread Safari Essay"},
                            "ReadingList": {
                                "DateAdded": _dt.datetime(2026, 12, 29, 8, 30)
                            },
                        },
                    ],
                },
            ],
        }

        xml_plist_str = _plistlib.dumps(safari_tree, fmt=_plistlib.FMT_XML).decode("utf-8")
        r_xml = process_migration(xml_plist_str, fmt="auto", include_archived=False, limit=10)
        self.assertEqual(r_xml["detected_format"], "safari_reading_list_plist")
        self.assertEqual(
            [e.url for e in r_xml["selected_entries"]],
            [
                "https://blog.example.org/freshest-unread",
                "https://notes.substack.com/p/airplane-bilingual",
            ],
        )

        with tempfile.TemporaryDirectory() as tmpdir:
            bplist_path = os.path.join(tmpdir, "Bookmarks.plist")
            with open(bplist_path, "wb") as bf:
                _plistlib.dump(safari_tree, bf, fmt=_plistlib.FMT_BINARY)
            loaded_txt, forced_fmt = load_export_text(bplist_path)
            self.assertEqual(forced_fmt, "safari_reading_list_plist")
            r_bin = process_migration(loaded_txt, fmt=forced_fmt or "auto", include_archived=False, limit=10)
            self.assertEqual(
                [e.url for e in r_bin["selected_entries"]],
                [
                    "https://blog.example.org/freshest-unread",
                    "https://notes.substack.com/p/airplane-bilingual",
                ],
            )
            self.assertEqual(
                r_bin["candidate_inferred_feeds"][0].feed_url,
                "https://notes.substack.com/feed",
            )


if __name__ == "__main__":
    unittest.main()
