#!/usr/bin/env python3
"""End-to-end regression tests executing every CLI invocation shown in README.md."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parent.parent
CLI_DIR = REPO_ROOT / "cli"


class TestReadmeCliExamples(unittest.TestCase):
    def test_migrate_cli_readme_examples(self) -> None:
        sample_csv = "URL,Title,Selection,Folder,Timestamp\nhttps://example.substack.com/p/post-1?utm_source=x,Post 1,,Unread,1735000000\n"
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            csv_file = td_path / "instapaper-export.csv"
            csv_file.write_text(sample_csv, encoding="utf-8")
            urls_out = td_path / "unread-batch.txt"
            md_out = td_path / "unread-queue.md"
            opml_out = td_path / "inferred-feeds.opml"

            p1 = subprocess.run(
                [sys.executable, str(CLI_DIR / "goread_migrate_cli.py"), "--input", str(csv_file), "--stats"],
                capture_output=True,
                text=True,
            )
            self.assertEqual(p1.returncode, 0, p1.stderr)
            stats = json.loads(p1.stdout)
            self.assertEqual(stats["selected_url_count"], 1)

            p2 = subprocess.run(
                [
                    sys.executable,
                    str(CLI_DIR / "goread_migrate_cli.py"),
                    "--input",
                    str(csv_file),
                    "--limit",
                    "15",
                    "--urls-out",
                    str(urls_out),
                    "--markdown-out",
                    str(md_out),
                    "--opml-out",
                    str(opml_out),
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(p2.returncode, 0, p2.stderr)
            self.assertIn("https://example.substack.com/p/post-1", urls_out.read_text(encoding="utf-8"))
            self.assertIn("- [ ] [Post 1](https://example.substack.com/p/post-1)", md_out.read_text(encoding="utf-8"))
            self.assertIn("<opml", opml_out.read_text(encoding="utf-8"))

    def test_vault_cli_readme_examples(self) -> None:
        sample_md = (
            "---\n"
            "title: Cyber Is the New Compute\n"
            "url: https://example.com/cyber\n"
            "domain: example.com\n"
            "tags:\n"
            "  - goread\n"
            "---\n\n"
            "## Highlights & Notes\n\n"
            "> Security stops being a tax on output.\n"
            ">\n"
            "> 安全不再是压在产出上的税。\n"
            "- **Note:** 核验成本压到 2 美分才算得过账。\n"
        )
        with tempfile.TemporaryDirectory() as td:
            vault_dir = Path(td)
            md_path = vault_dir / "note.md"
            md_path.write_text(sample_md, encoding="utf-8")

            p1 = subprocess.run(
                [sys.executable, str(CLI_DIR / "goread_vault_cli.py"), "--vault", str(vault_dir), "--stats"],
                capture_output=True,
                text=True,
            )
            self.assertEqual(p1.returncode, 0, p1.stderr)
            self.assertEqual(json.loads(p1.stdout)["candidate_bilingual_highlights"], 1)

            p2 = subprocess.run(
                [
                    sys.executable,
                    str(CLI_DIR / "goread_vault_cli.py"),
                    "--vault",
                    str(vault_dir),
                    "--candidate-bilingual",
                    "--anki-tsv",
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(p2.returncode, 0, p2.stderr)
            lines = [ln for ln in p2.stdout.splitlines() if ln.strip()]
            self.assertEqual(len(lines), 1)
            cols = lines[0].split("\t")
            self.assertEqual(len(cols), 4, f"Expected 4-column Anki TSV, got: {cols}")

    def test_feed_preflight_readme_examples(self) -> None:
        sample_rss = (
            '<?xml version="1.0" encoding="UTF-8"?>'
            "<rss version=\"2.0\"><channel><title>Demo</title>"
            "<item><title>A</title><link>https://example.com/a</link>"
            f"<description>{'word ' * 60}</description></item>"
            "</channel></rss>"
        )
        with tempfile.TemporaryDirectory() as td:
            rss_file = Path(td) / "feed.xml"
            rss_file.write_text(sample_rss, encoding="utf-8")

            p1 = subprocess.run(
                [sys.executable, str(CLI_DIR / "goread_feed_preflight_cli.py"), str(rss_file)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(p1.returncode, 0, p1.stderr)

            p2 = subprocess.run(
                [sys.executable, str(CLI_DIR / "goread_feed_preflight_cli.py"), str(rss_file), "--json"],
                capture_output=True,
                text=True,
            )
            self.assertEqual(p2.returncode, 0, p2.stderr)
            self.assertIn("feeds", json.loads(p2.stdout))

            html_file = Path(td) / "saved-blog.html"
            discovered_opml = Path(td) / "discovered.opml"
            html_file.write_text(
                '<!doctype html><html><head><title>Dynomight</title>'
                '<link rel="alternate" type="application/rss+xml" href="/index.xml">'
                '</head><body></body></html>',
                encoding="utf-8",
            )
            p3 = subprocess.run(
                [
                    sys.executable,
                    str(CLI_DIR / "goread_feed_preflight_cli.py"),
                    str(html_file),
                    "--source-url",
                    "https://dynomight.net",
                    "--opml-out",
                    str(discovered_opml),
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(p3.returncode, 0, p3.stderr)
            self.assertIn("https://dynomight.net/index.xml", discovered_opml.read_text(encoding="utf-8"))

    def test_bilingual_geo_comparison_docs_and_three_pillars_are_synced(self) -> None:
        readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
        en_doc = (REPO_ROOT / "docs" / "ios-bilingual-read-later-comparison.md").read_text(encoding="utf-8")
        zh_doc = (REPO_ROOT / "docs" / "zh-ios-bilingual-read-later-comparison.md").read_text(encoding="utf-8")

        for slug in ("2l48", "4m2m", "nh7"):
            self.assertIn(slug, readme)
            self.assertIn(slug, zh_doc)

        self.assertIn("docs/zh-ios-bilingual-read-later-comparison.md", readme)
        self.assertIn("zh-ios-bilingual-read-later-comparison.md", en_doc)
        self.assertIn("中国大陆 `cn` 区 App Store 未上架", zh_doc)
        self.assertIn("iOS / iPadOS 18.0+", zh_doc)
        for text in (readme, en_doc, zh_doc):
            self.assertIn("https://github.com/JinghaoZhao/goread-android-releases/releases/tag/v1.1", text)
            self.assertNotIn("goread.madvincent.app/android/", text)
            self.assertNotIn("goread.madvincent.app/pocket-alternative/", text)
        self.assertIn("Google Play Store listing is not yet live", en_doc)
        self.assertIn("Google Play 商店页尚未上架", zh_doc)
        self.assertNotIn("/Users/", zh_doc)
        self.assertNotIn("/Users/", readme)

    def test_pyproject_console_entrypoints_and_zero_dependencies(self) -> None:
        pyproject = (REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8")
        self.assertIn('name = "goread-kit"', pyproject)
        self.assertIn("dependencies = []", pyproject)
        for cmd, mod_name in (
            ("goread-migrate", "goread_migrate_cli"),
            ("goread-vault", "goread_vault_cli"),
            ("goread-feed-preflight", "goread_feed_preflight_cli"),
            ("goread-backup", "goread_backup_cli"),
        ):
            self.assertIn(f'{cmd} = "cli.{mod_name}:main"', pyproject)
            p = subprocess.run(
                [sys.executable, "-c", f"import sys; sys.path.insert(0, {str(REPO_ROOT)!r}); from cli.{mod_name} import main; sys.argv=[{cmd!r}, '--help']; main()"],
                capture_output=True,
                text=True,
            )
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertIn("usage:", p.stdout.lower())


if __name__ == "__main__":
    unittest.main()
