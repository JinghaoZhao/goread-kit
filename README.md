# goread-kit

**Zero-dependency local-first CLI & SwiftUI companion toolkit for bilingual long-form reading, RSS/JSON Feed offline preflight, and Obsidian / Anki workflows.**

Built around **[GoRead](https://goread.madvincent.app/#preview)** (an original-first bilingual read-later & RSS reader for iPhone and iPad), and usable standalone with any local Markdown vault, OPML subscription list, or read-later CSV/HTML archive.

- **Zero third-party Python dependencies** (Python 3.9+ standard library only)
- **Zero network calls** (100% offline local file processing; privacy-safe `--stats` defaults)
- **MIT Licensed**

---

## Included Tools

### 1. `cli/goread_migrate_cli.py` — Read-Later Archive & OPML Migrator
Cleanly migrates local exports from **Pocket** (`ril_export.html` or CSV), **Instapaper** CSV, **Readwise Reader** CSV, or **Safari / Chrome Bookmarks HTML**:
- Strips tracking query parameters (`utm_*`, `fbclid`, `gclid`, `msclkid`, `mc_eid`, etc.) and normalizes canonical HTTP(S) URLs.
- Filters out already-archived/read items while preserving unread articles in small, digestible batches (default `--limit 10` so you actually read what you import instead of recreating a 2,000-tab graveyard).
- Infers candidate Substack / Medium / blog RSS feeds and emits a clean **OPML 2.0** file.

```bash
# Privacy-safe aggregate summary (prints counts only, no raw URLs)
python3 cli/goread_migrate_cli.py --input ~/Downloads/instapaper-export.csv --stats

# Export top 15 unread URLs + inferred OPML subscriptions
python3 cli/goread_migrate_cli.py \
  --input ~/Downloads/ril_export.html \
  --limit 15 \
  --urls-out unread-batch.txt \
  --opml-out inferred-feeds.opml
```

### 2. `cli/goread_vault_cli.py` — Obsidian Bilingual Highlights -> Anki TSV & Search
Parses Markdown notes and highlight hubs exported by GoRead (`ObsidianExporter` / `ArticleMarkdownExporter`):
- Preserves monolingual excerpts, 2-block candidate `(original, translation)` bilingual pairs, and reader margin notes (`- **Note:** ...`) without corrupting multi-paragraph quotes.
- Streams 4-column tab-separated **Anki TSV** flashcards (`Front`, `Back`, `Source`, `Tags`) to standard output (`--anki-tsv`) or structured JSON (`--json`). When importing into Anki (*File -> Import*), choose **Tab** as the field separator and map columns 1–4 to Front, Back, a Source field on your note type (if you want to keep the article title/URL), and Tags.

```bash
# Audit candidate bilingual highlight coverage in your Obsidian vault
python3 cli/goread_vault_cli.py --vault ~/Obsidian/MyVault/GoRead --stats

# Stream candidate bilingual highlights + notes into a 4-column Anki TSV file
python3 cli/goread_vault_cli.py \
  --vault ~/Obsidian/MyVault/GoRead \
  --candidate-bilingual \
  --anki-tsv > goread-anki-cards.tsv
```

### 3. `cli/goread_feed_preflight_cli.py` — Offline RSS / Atom / JSON Feed Readiness Estimator
Static analyzer for local **RSS 2.0**, **Atom**, **JSON Feed 1.1**, and **OPML 2.0** files:
- Estimates whether feed items carry enough inline prose (`>= 200` translatable prose characters after stripping `<code>`, `<pre>`, `<table>`, `<script>`) for immediate offline reading, or whether they are truncated teaser feeds that require full-web extraction before boarding a flight.

```bash
python3 cli/goread_feed_preflight_cli.py feed.xml
python3 cli/goread_feed_preflight_cli.py subscriptions.opml --json
```

### 4. `swift/LinkSafeDoubleTapTextView.swift` — Link-Safe Paragraph Double-Tap (`UITextView` + SwiftUI)
Standalone SwiftUI + TextKit reference snippet accompanying our engineering write-up:
- **[Designing an Original-First Bilingual Reader on iOS: Per-Article Mode State, Link-Safe Double-Tap, and Honest Feed/TTS Boundaries](https://dev.to/jinghaozhao/designing-an-original-first-bilingual-reader-on-ios-per-article-mode-state-link-safe-double-tap-2l48)**
- Shows how to hit-test laid-out glyphs so double-tapping a paragraph toggles inline translation **without** intercepting taps on inline hyperlinks or breaking native iOS text selection.

---

## Running Tests

```bash
python3 -m unittest discover -s tests -p "test_*.py" -v
```

---

## About GoRead (iOS / iPadOS)

**GoRead** (`v1.1`, iOS 18.0+) is an ink-and-Xuan-paper read-later and RSS app built for people who read technical essays, research blogs, and long-form journalism in a second language:
- **Original-first flow**: Read clean English/foreign prose without visual clutter; double-tap any tough paragraph for inline translation (free on-device Apple Translation once language packs are downloaded, or optional BYOK API), and long-press a paragraph in `v1.1` to preview original + translation + your note on one card.
- **Interactive Web Demo (no install)**: [https://goread.madvincent.app/#preview](https://goread.madvincent.app/#preview) *(switch reading modes and tap paragraphs to generate Xuan-paper quote cards in the browser)*
- **App Store (Free core)**: [https://apps.apple.com/app/id6845899205](https://apps.apple.com/app/id6845899205) *(Available on US, UK, CA, AU, SG, JP, TW, HK, NO, DE, FR and international storefronts; not available on the Mainland China `cn` storefront / 暂未在中国大陆国区上架)*

### Related Local-First Open Source by [@madvincent4](https://x.com/madvincent4)
- **[PodLocal](https://github.com/JinghaoZhao/podlocal)** — Open-source, local-first AI podcast player & bilingual note studio powered by Apple Silicon MLX (`75x` real-time local transcription + zero-`HF_TOKEN` CoreML speaker diarization).

---

## 中文简介

`goread-kit` 是围绕 iOS / iPadOS 双语稍后读应用 **[GoRead](https://goread.madvincent.app/#preview)** 开源的零依赖本地配套工具集（仅使用 Python 3 标准库、零联网请求、MIT 协议）：
1. **`goread_migrate_cli.py`**：将 Pocket / Instapaper / Readwise Reader / 浏览器书签导出文件在本地去重、剥离追踪参数，生成精简待读批次与 OPML 订阅源；
2. **`goread_vault_cli.py`**：解析导出到 Obsidian 的中英双语高亮与段落批注，一键生成 **Anki 记忆卡 TSV**；
3. **`goread_feed_preflight_cli.py`**：飞行模式前静态体检 RSS / Atom / JSON Feed 订阅源是全文输出还是截断摘要；
4. **`LinkSafeDoubleTapTextView.swift`**：SwiftUI 中兼顾原生选词、内联超链接点击与段落双击切换译文的 `UITextView` 字形命中参考实现。

## License

MIT © [Jinghao Zhao](https://github.com/JinghaoZhao) ([@madvincent4](https://x.com/madvincent4))
