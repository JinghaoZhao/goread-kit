#!/usr/bin/env python3
"""Unit tests verifying `goread_vault_cli.py` against GoRead's exact iOS export format."""

from __future__ import annotations
import sys as _sys, pathlib as _pl; _sys.path.insert(0, str(_pl.Path(__file__).resolve().parent.parent / "cli"))

import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import goread_vault_cli as cli  # noqa: E402


SAMPLE_SINGLE_ARTICLE_EXPORT = """---
title: "A Lake at First Light"
url: "https://example.com/articles/lake-first-light"
domain: "example.com"
author: "Field Notes"
published: "2026-12-18T08:00:00Z"
saved: "2026-12-21T18:00:00Z"
tags:
  - goread
---
# A Lake at First Light

<https://example.com/articles/lake-first-light>

Field Notes

2026-12-18

## TL;DR

**Quiet observation before sunrise.**

- Original prose stays primary.

At dawn, a single red sail glides across the lake.

The update may cut latency by up to 20% under light load.

## Highlights & Notes

> At dawn, a single red sail glides across the lake.
> 
> 清晨，一叶红帆轻轻滑过湖面。

- **Note:** Opening image for Slide 3 check.
  Second line of personal note.

> The update may cut latency by up to 20% under light load.
"""

SAMPLE_HIGHLIGHTS_HUB_EXPORT = """---
title: "GoRead Highlights"
saved: "2026-12-21T20:00:00Z"
tags:
  - goread
  - highlights
---
# Highlights & Notes

## Designing &amp; Testing \\[iOS\\] Readers

<https://example.org/ios-readers>

> La mise en cache locale n'assure pas la traduction hors ligne.
> 
> 本地缓存并不保证离线可翻译。

## Local Note Only

example.net

> =First paragraph starting with equals sign.
> 
> Second paragraph of original excerpt.
> 
> Third block translation.

- **Note:** Multi-block note check
"""


class GoReadVaultCLITests(unittest.TestCase):
    def test_single_article_export_parses_bilingual_and_monolingual_highlights(self) -> None:
        entries = cli.parse_goread_markdown(SAMPLE_SINGLE_ARTICLE_EXPORT, "A Lake at First Light.md")
        self.assertEqual(len(entries), 2)

        first = entries[0]
        self.assertEqual(first.article_title, "A Lake at First Light")
        self.assertEqual(first.source_url, "https://example.com/articles/lake-first-light")
        self.assertEqual(first.domain, "example.com")
        self.assertEqual(first.author, "Field Notes")
        self.assertTrue(first.is_bilingual)
        self.assertEqual(first.original, "At dawn, a single red sail glides across the lake.")
        self.assertEqual(first.translation, "清晨，一叶红帆轻轻滑过湖面。")
        self.assertEqual(first.note, "Opening image for Slide 3 check.\nSecond line of personal note.")

        second = entries[1]
        self.assertFalse(second.is_bilingual)
        self.assertEqual(second.original, "The update may cut latency by up to 20% under light load.")
        self.assertIsNone(second.translation)
        self.assertIsNone(second.note)

    def test_consolidated_highlights_hub_and_heading_unescape(self) -> None:
        entries = cli.parse_goread_markdown(SAMPLE_HIGHLIGHTS_HUB_EXPORT, "GoRead-Highlights.md")
        self.assertEqual(len(entries), 2)

        self.assertEqual(entries[0].article_title, "Designing & Testing [iOS] Readers")
        self.assertEqual(entries[0].source_url, "https://example.org/ios-readers")
        self.assertTrue(entries[0].is_bilingual)

        # 3-block highlight must be flagged ambiguous rather than silently mis-splitting
        self.assertEqual(entries[1].article_title, "Local Note Only")
        self.assertEqual(entries[1].domain, "example.net")
        self.assertTrue(entries[1].ambiguous_blocks)
        self.assertFalse(entries[1].is_bilingual)

    def test_extensionless_linked_vault_file_discovery_and_cli_modes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            vault = Path(tmp) / "GoRead"
            vault.mkdir()
            # Direct `hasLinkedVaultFolder` write without `.md` extension
            (vault / "A Lake at First Light").write_text(SAMPLE_SINGLE_ARTICLE_EXPORT, encoding="utf-8")
            # Hidden file should be ignored
            (vault / ".hidden.md").write_text(SAMPLE_SINGLE_ARTICLE_EXPORT, encoding="utf-8")

            bilingual = cli.load_highlights(vault, bilingual_only=True)
            self.assertEqual(len(bilingual), 1)
            self.assertEqual(bilingual[0].translation, "清晨，一叶红帆轻轻滑过湖面。")

            searched = cli.load_highlights(vault, search="under light load")
            self.assertEqual(len(searched), 1)
            self.assertFalse(searched[0].is_bilingual)

            tsv = cli.format_anki_tsv(cli.parse_goread_markdown(SAMPLE_HIGHLIGHTS_HUB_EXPORT))
            rows = [r.split("\t") for r in tsv.strip().splitlines()]
            self.assertEqual(len(rows), 2)
            self.assertEqual(rows[0][3], "goread::candidate-bilingual")
            # Formula injection guard (`=` prefixed with `'`)
            self.assertTrue(rows[1][0].startswith("'=First paragraph"))

            # Verify CLI `--stats` exit code
            rc = cli.main(["--vault", str(vault), "--stats"])
            self.assertEqual(rc, 0)

    def test_dotted_extensionless_title_and_two_paragraph_monolingual_caveat(self) -> None:
        synthetic_swift_62 = """---
title: "Swift 6.2"
url: "https://example.org/swift-6-2"
domain: "example.org"
saved: "2026-12-21T22:00:00Z"
tags:
  - goread
---
# Swift 6.2

<https://example.org/swift-6-2>

## Highlights & Notes

> Actors isolate mutable state across concurrency domains.
> 
> Actor 在并发域之间隔离可变状态。

> First English paragraph of a two-paragraph monolingual excerpt.
> 
> Second English paragraph without any translation.
"""
        with tempfile.TemporaryDirectory() as tmp:
            vault = Path(tmp) / "GoRead"
            vault.mkdir()
            dotted_file = vault / "Swift 6.2"
            dotted_file.write_text(synthetic_swift_62, encoding="utf-8")

            # Both single-file entry and directory scan must discover `Swift 6.2`
            from_single = cli.load_highlights(dotted_file)
            from_dir = cli.load_highlights(vault)
            self.assertEqual(len(from_single), 2)
            self.assertEqual(len(from_dir), 2)

            # Because GoRead Markdown exports lack per-block language tags, a
            # 2-paragraph monolingual quote also matches heuristic `is_candidate_bilingual`
            candidates = cli.load_highlights(vault, bilingual_only=True)
            self.assertEqual(len(candidates), 2)
            self.assertTrue(all(c.is_candidate_bilingual for c in candidates))

    def test_obsidian_moc_generation_groups_by_domain_and_links_notes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            vault = Path(tmp) / "GoRead"
            vault.mkdir()
            (vault / "A Lake at First Light.md").write_text(
                SAMPLE_SINGLE_ARTICLE_EXPORT, encoding="utf-8"
            )
            (vault / "GoRead-Highlights.md").write_text(
                SAMPLE_HIGHLIGHTS_HUB_EXPORT, encoding="utf-8"
            )
            moc_out = Path(tmp) / "GoRead-MOC.md"
            rc = cli.main(["--vault", str(vault), "--obsidian-moc", str(moc_out)])
            self.assertEqual(rc, 0)
            self.assertTrue(moc_out.is_file())
            moc_text = moc_out.read_text(encoding="utf-8")
            self.assertIn('title: "GoRead Bilingual Reading Map"', moc_text)
            self.assertIn("total_highlights: 4", moc_text)
            self.assertIn("candidate_bilingual_highlights: 2", moc_text)
            self.assertIn("## example.com", moc_text)
            self.assertIn("## example.org", moc_text)
            self.assertIn("### [[A Lake at First Light]]", moc_text)
            self.assertIn(
                "### [[GoRead-Highlights|Designing & Testing [iOS) Readers]]",
                moc_text,
            )
            self.assertIn("> [!quote] Candidate Bilingual", moc_text)
            self.assertIn("> 清晨，一叶红帆轻轻滑过湖面。", moc_text)
            self.assertIn("- **Note:** Opening image for Slide 3 check.", moc_text)


if __name__ == "__main__":
    unittest.main()
