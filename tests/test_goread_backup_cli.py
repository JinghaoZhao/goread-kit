import base64
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from cli.goread_backup_cli import (
    BackupValidationError,
    compute_translation_id,
    load_and_verify_backup,
    main as backup_main,
)


def _make_sample_envelope(tamper_sha: bool = False, tamper_translation_id: bool = False) -> bytes:
    art_id = "11111111-2222-3333-4444-555555555555"
    col_id = "AAAAAAAA-BBBB-CCCC-DDDD-EEEEEEEEEEEE"
    orig_p = "If you do not build multi-device sync at first, your app stays self-contained."
    trans_p = "如果一开始先不做多设备云同步，整个应用就能保持自包含。"
    tid = "deadbeef" if tamper_translation_id else compute_translation_id(orig_p, "zh")

    payload = {
        "createdAt": 820108800.0,  # 2026-12-28T00:00:00Z in Apple Reference Date
        "articles": [
            {
                "id": art_id,
                "url": "https://dynomight.net/feed-readers/",
                "title": "Why people don't use RSS readers",
                "domain": "dynomight.net",
                "savedAt": 820191600.0,
                "originalContent": "<p>First paragraph of saved offline essay.</p><p>" + orig_p + "</p>",
                "parsedBlocksJSON": None,
                "translatedContent": None,
                "articleDescription": "RSS onboarding essay",
                "imageURL": None,
                "readingTime": 6,
                "author": "Dynomight",
                "publishedAt": None,
                "isRead": False,
                "readingMode": "bilingual",
                "translationStatus": "partial",
                "translationLanguage": "zh",
                "translationContentHash": None,
                "translatedBlockCount": 1,
                "translatableBlockCount": 2,
                "lastReadPosition": 0.42,
                "isDownloaded": True,
                "sourceApp": "com.apple.mobilesafari",
                "collectionIDs": [col_id],
            }
        ],
        "collections": [
            {
                "id": col_id,
                "name": "Architecture",
                "emoji": "📐",
                "colorHex": "#0E6851",
                "createdAt": 820190000.0,
            }
        ],
        "translations": [
            {
                "id": tid,
                "originalText": orig_p,
                "translatedText": trans_p,
                "language": "zh",
                "createdAt": 820192000.0,
            }
        ],
        "states": [
            {
                "articleID": art_id,
                "parseStatus": "ready",
                "errorCategory": None,
                "retryAfter": None,
                "contentVersion": "v1",
                "readingStatus": "reading",
                "anchorJSON": None,
                "offlineManifestJSON": None,
                "retainOffline": True,
            }
        ],
        "annotations": [
            {
                "id": "99999999-8888-7777-6666-555555555555",
                "articleID": art_id,
                "articleTitle": "Why people don't use RSS readers",
                "articleDomain": "dynomight.net",
                "articleURL": "https://dynomight.net/feed-readers/",
                "blockID": "b-2",
                "blockOrderIndex": 1,
                "originalExcerpt": orig_p,
                "translatedExcerpt": trans_p,
                "note": "Local-first persistence boundary.",
                "highlightColor": "amber",
                "isWholeBlockHighlighted": True,
                "rangeSpans": [],
                "createdAt": 820192500.0,
                "updatedAt": 820192500.0,
            }
        ],
        "summaries": [
            {
                "articleID": art_id,
                "language": "en",
                "headline": "RSS adoption stalls on feed discovery rather than feed protocols.",
                "takeaways": ["Autodiscover alternate link tags locally."],
                "engineLabel": "Local",
                "contentHash": "abc",
                "generatedAt": 820193000.0,
            }
        ],
        "feeds": [
            {
                "id": "77777777-6666-5555-4444-333333333333",
                "feedURL": "https://dynomight.net/feed.xml",
                "siteURL": "https://dynomight.net/",
                "title": "Dynomight",
                "addedAt": 820190500.0,
                "importedArticleCount": 15,
            }
        ],
    }
    raw_body = json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
    sha = "0" * 64 if tamper_sha else hashlib.sha256(raw_body).hexdigest()
    envelope = {
        "format": "GoReadLibrary",
        "version": 1,
        "payload": base64.b64encode(raw_body).decode("ascii"),
        "sha256": sha,
    }
    return json.dumps(envelope, sort_keys=True).encode("utf-8")


class TestGoReadBackupCli(unittest.TestCase):
    def test_verifies_package_directory_privacy_stats_and_unpacks_markdown_opml(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            pkg = Path(tmp) / "Sample.goreadbackup"
            (pkg / "resources").mkdir(parents=True)
            (pkg / "library.json").write_bytes(_make_sample_envelope())

            res = load_and_verify_backup(pkg)
            stats = res["stats"]
            self.assertTrue(stats["envelope_verified"])
            self.assertEqual(stats["created_at_utc"], "2026-12-28T00:00:00Z")
            self.assertEqual(stats["total_articles"], 1)
            self.assertEqual(stats["reading_mode_counts"]["bilingual"], 1)
            self.assertEqual(stats["cached_paragraph_translations_count"], 1)
            self.assertEqual(stats["annotations_count"], 1)
            self.assertEqual(stats["feeds_count"], 1)

            md_out = Path(tmp) / "unpacked.md"
            opml_out = Path(tmp) / "feeds.opml"
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = backup_main(
                    [
                        str(pkg),
                        "--stats",
                        "--markdown-out",
                        str(md_out),
                        "--opml-out",
                        str(opml_out),
                    ]
                )
            self.assertEqual(rc, 0)
            stdout_text = buf.getvalue()
            # Privacy default: --stats without --show-articles must not leak article URLs into stdout
            self.assertNotIn("dynomight.net/feed-readers", stdout_text)

            md_text = md_out.read_text(encoding="utf-8")
            self.assertIn("readingMode=bilingual", md_text)
            self.assertIn("scroll=0.42", md_text)
            self.assertIn("如果一开始先不做多设备云同步", md_text)
            self.assertIn("- **Note:** Local-first persistence boundary.", md_text)

            opml_text = opml_out.read_text(encoding="utf-8")
            self.assertIn('xmlUrl="https://dynomight.net/feed.xml"', opml_text)

    def test_rejects_tampered_envelope_sha256_or_corrupted_translation_hash(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bad_sha = Path(tmp) / "bad-sha.json"
            bad_sha.write_bytes(_make_sample_envelope(tamper_sha=True))
            with self.assertRaises(BackupValidationError):
                load_and_verify_backup(bad_sha)

            bad_tr = Path(tmp) / "bad-tr.json"
            bad_tr.write_bytes(_make_sample_envelope(tamper_translation_id=True))
            err_buf = io.StringIO()
            with redirect_stderr(err_buf):
                rc = backup_main([str(bad_tr)])
            self.assertEqual(rc, 1)
            self.assertIn("SHA-256 key verification", err_buf.getvalue())


if __name__ == "__main__":
    unittest.main()
