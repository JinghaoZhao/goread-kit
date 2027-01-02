# goread-kit

[![CI](https://github.com/JinghaoZhao/goread-kit/actions/workflows/ci.yml/badge.svg)](https://github.com/JinghaoZhao/goread-kit/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/JinghaoZhao/goread-kit)](https://github.com/JinghaoZhao/goread-kit/releases)
[![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue.svg)](pyproject.toml)
[![Zero Dependencies](https://img.shields.io/badge/dependencies-0-brightgreen.svg)](pyproject.toml)

**Zero-dependency local-first CLI & SwiftUI companion toolkit for bilingual long-form reading, Mozilla Pocket / Instapaper archive migration, RSS/JSON Feed offline preflight, and Obsidian / Anki workflows.**

Built around **[GoRead](https://goread.madvincent.app/#preview)** (`v1.2`, iOS / iPadOS 18.0+ on App Store, plus signed Android 8.0+ APK & Obtainium feed via [`goread-android-releases`](https://github.com/JinghaoZhao/goread-android-releases/releases/tag/v1.1) — an original-first bilingual read-later, RSS, X Articles, and commute-audio reader), and usable standalone with any local Markdown vault, OPML subscription list, or read-later CSV/HTML archive.

- **Zero third-party Python dependencies** (Python 3.9+ standard library only)
- **Zero network calls** (100% offline local file processing; privacy-safe `--stats` defaults)
- **Live Zero-Upload Browser Workbench (`GitHub Pages`)**: **[https://zhaojinghao.com/goread-kit/](https://zhaojinghao.com/goread-kit/)** (runs all 4 tools directly in your browser tab with zero uploads: discover hidden blog RSS/Atom/JSON Feeds & audit full text, convert Pocket/Instapaper exports to `.opml` / `.md`, turn Obsidian bilingual `.md` highlights into 4-column Anki `.tsv` cards, and verify/unpack GoRead `.goreadbackup` `library.json` archives — plus [Post-Pocket iOS Buyer Guide](https://zhaojinghao.com/goread-kit/ios-bilingual-read-later-obsidian.html), [中文选型指南](https://zhaojinghao.com/goread-kit/zh-ios-bilingual-read-later-obsidian.html) & [`llms.txt`](https://zhaojinghao.com/goread-kit/llms.txt))
- **One-line execution via `uvx` or `pipx`** (`goread-migrate`, `goread-vault`, `goread-feed-preflight`, `goread-backup`) — or run directly with `python3` after cloning
- **MIT Licensed**
- **Full Architectural Comparison & Buyer FAQ:** [English Comparison (`GoRead` vs. `GoodLinks`, `Readwise Reader`, `Voicepaper`, `Feedglot`, `Obsidian Web Clipper`)](docs/ios-bilingual-read-later-comparison.md) · [中文横向对比与 Pocket 停服迁移 / Obsidian 离线双语指南](docs/zh-ios-bilingual-read-later-comparison.md)

## Quick Run (No Clone Needed)

```bash
# Run any of the 4 CLIs directly with uvx (or install globally via pipx)
uvx --from git+https://github.com/JinghaoZhao/goread-kit.git goread-migrate --input ~/Downloads/ril_export.html --stats
uvx --from git+https://github.com/JinghaoZhao/goread-kit.git goread-vault --vault ~/Obsidian/MyVault/GoRead --stats
uvx --from git+https://github.com/JinghaoZhao/goread-kit.git goread-feed-preflight subscriptions.opml
uvx --from git+https://github.com/JinghaoZhao/goread-kit.git goread-backup ~/Downloads/GoRead.goreadbackup --stats

# Or install all four commands (goread-migrate, goread-vault, goread-feed-preflight, goread-backup) via pipx
pipx install git+https://github.com/JinghaoZhao/goread-kit.git
```

---

## Included Tools

### 1. `cli/goread_migrate_cli.py` — Mozilla Pocket / Omnivore / GoodLinks / Safari Reading List / Wallabag / Instapaper / Raindrop.io / Readwise Migrator (`v0.1.5+`)
Cleanly migrates local exports from **Mozilla Pocket** (`ril_export.html` or CSV), **Omnivore** (`metadata_*.json` or direct `.zip` export bundles), **GoodLinks** JSON (`links.json`), **Apple Safari Reading List** (`Bookmarks.plist`, both binary `bplist00` and XML plist via Python stdlib `plistlib`, filtering out already-viewed `DateLastViewed` items), **Wallabag v2** JSON, **Instapaper** CSV, **Raindrop.io** CSV, **Readwise Reader** CSV, or **Safari / Chrome Bookmarks HTML**:
- Strips tracking query parameters (`utm_*`, `fbclid`, `gclid`, `msclkid`, `mc_eid`, etc.) and normalizes canonical HTTP(S) URLs.
- Filters out already-archived/read items while preserving unread articles in small, digestible batches (default `--limit 10` so you actually read what you import instead of recreating a 2,000-tab graveyard).
- Infers candidate Substack / Medium / blog RSS feeds and emits a clean **OPML 2.0** file, plus an optional portable **Markdown reading queue (`--markdown-out`)** directly openable in GoRead (`iOS` & `Android`) or Obsidian.

```bash
# Privacy-safe aggregate summary (prints counts only, no raw URLs)
python3 cli/goread_migrate_cli.py --input ~/Downloads/instapaper-export.csv --stats
python3 cli/goread_migrate_cli.py --input ~/Downloads/GoodLinks-Export.json --stats
python3 cli/goread_migrate_cli.py --input ~/Library/Safari/Bookmarks.plist --stats

# Export top 15 unread URLs, portable Markdown reading queue, and inferred OPML subscriptions
python3 cli/goread_migrate_cli.py \
  --input ~/Downloads/ril_export.html \
  --limit 15 \
  --urls-out unread-batch.txt \
  --markdown-out unread-queue.md \
  --opml-out inferred-feeds.opml
```

### 2. `cli/goread_vault_cli.py` — Obsidian Bilingual Highlights -> Anki TSV, Obsidian MOC & Search (`v0.1.6+`)
Parses Markdown notes and highlight hubs exported by GoRead (`ObsidianExporter` / `ArticleMarkdownExporter`):
- Preserves monolingual excerpts, 2-block candidate `(original, translation)` bilingual pairs, and reader margin notes (`- **Note:** ...`) without corrupting multi-paragraph quotes.
- Streams 4-column tab-separated **Anki TSV** flashcards (`Front`, `Back`, `Source`, `Tags`) to standard output (`--anki-tsv`), builds a zero-plugin domain-grouped **Obsidian Map-of-Content hub (`--obsidian-moc GoRead-MOC.md`)** with native `[[WikiLinks]]` and `[!quote]` callouts, or emits structured JSON (`--json`). When importing into Anki (*File -> Import*), choose **Tab** as the field separator and map columns 1–4 to Front, Back, a Source field on your note type (if you want to keep the article title/URL), and Tags.

```bash
# Audit candidate bilingual highlight coverage in your Obsidian vault
python3 cli/goread_vault_cli.py --vault ~/Obsidian/MyVault/GoRead --stats

# Stream candidate bilingual highlights + notes into a 4-column Anki TSV file
python3 cli/goread_vault_cli.py \
  --vault ~/Obsidian/MyVault/GoRead \
  --candidate-bilingual \
  --anki-tsv > goread-anki-cards.tsv

# Generate a zero-plugin Obsidian Map-of-Content hub grouped by publication domain
python3 cli/goread_vault_cli.py \
  --vault ~/Obsidian/MyVault/GoRead \
  --obsidian-moc ~/Obsidian/MyVault/GoRead-MOC.md
```

### 3. `cli/goread_feed_preflight_cli.py` — Offline RSS / Atom / JSON Feed Readiness Estimator, Inline SVG Counter & HTML Feed Autodiscovery (`v0.1.7+`)
Static analyzer for local **RSS 2.0**, **Atom**, **JSON Feed 1.1**, **OPML 2.0**, and saved **HTML web pages**:
- Estimates whether feed items carry enough inline prose (`>= 200` translatable prose characters after stripping `<code>`, `<pre>`, `<table>`, `<script>`) for immediate offline reading, counts top-level inline `<svg>` technical diagram blocks (`inline_svg_blocks` / `inline_svg_count`, pairing with GoRead `v1.2` offline vector SVG rendering), or flags truncated teaser feeds that require full-web extraction before boarding a flight.
- **Offline HTML `<link rel="alternate">` Feed Autodiscovery (`v0.1.2+`):** Extracts RSS, Atom, and JSON Feed endpoints embedded in saved `.html` blog pages (resolving relative paths via `<base href>` or `--source-url` while filtering out non-feed WordPress `wp-json`/`oembed` endpoints) and optionally exports them directly as an **OPML 2.0** subscription file (`--opml-out`).

```bash
python3 cli/goread_feed_preflight_cli.py feed.xml
python3 cli/goread_feed_preflight_cli.py subscriptions.opml --json
python3 cli/goread_feed_preflight_cli.py saved-blog.html --source-url https://dynomight.net --opml-out discovered.opml
```

### 4. `cli/goread_backup_cli.py` — Offline `.goreadbackup` SHA-256 Verifier & Open Markdown/OPML Unpacker (`v0.1.3+`)
Audits and unpacks self-contained GoRead library backups (`.goreadbackup` folders or `library.json` envelopes) with zero vendor lock-in:
- Verifies the outer `GoReadLibrary` `v1` SHA-256 digest over raw `payload` bytes and checks every cached paragraph translation's deterministic SHA-256 key (`SHA256("{text}-{language}")`).
- Reports privacy-safe aggregate counts (`--stats`, including per-article persisted `readingMode` counts across `original`, `bilingual`, and `translated`) without leaking titles or URLs to terminal logs unless `--show-articles` is passed.
- Unpacks every saved article (with persisted `readingMode`, `lastReadPosition`, summaries, and bilingual highlights) to portable Markdown (`--markdown-out`) and saved feed subscriptions to standard **OPML 2.0** (`--opml-out`).

```bash
python3 cli/goread_backup_cli.py ~/Downloads/GoRead.goreadbackup --stats
python3 cli/goread_backup_cli.py ~/Downloads/GoRead.goreadbackup --markdown-out unpacked.md --opml-out feeds.opml
```

### 5. `swift/LinkSafeDoubleTapTextView.swift` & Engineering Deep-Dives
Standalone SwiftUI + TextKit reference snippet and production architecture write-ups from building GoRead on iOS:
- **Pillar 1 (TextKit & Reader State Machine):** *[Designing an Original-First Bilingual Reader on iOS: Per-Article Mode State, Link-Safe Double-Tap, and Honest Feed/TTS Boundaries](https://dev.to/jinghaozhao/designing-an-original-first-bilingual-reader-on-ios-per-article-mode-state-link-safe-double-tap-2l48)* — hit-testing laid-out glyphs so double-tapping a paragraph toggles inline translation **without** intercepting taps on inline hyperlinks or breaking native iOS text selection.
- **Pillar 2 (On-Device Neural TTS & Core ML):** *[Running On-Device Qwen3-TTS in an iOS Bilingual Reader: Core ML GPU Exclusion, URL Prosody Stripping, and a 300 MB PCM Cache](https://dev.to/jinghaozhao/running-on-device-qwen3-tts-in-an-ios-bilingual-reader-core-ml-gpu-exclusion-url-prosody-4m2m)* — keeping neural speech synthesis responsive on iPhone while skipping code blocks/tables and alternating original + translated paragraphs.
- **Pillar 3 (Chinese SwiftUI/UIKit Gesture Isolation & Zero-Redirect BYOK Hardening):** *[在 iOS 18+ 构建本地优先双语阅读器的四个客户端细节：UITextView 链接安全双击、RenderSignature 缓存与 BYOK 零重定向加固](https://dev.to/jinghaozhao/zai-ios-18-gou-jian-ben-di-you-xian-shuang-yu-yue-du-qi-de-si-ge-ke-hu-duan-xi-jie-uitextview-lian-jie-an-quan-shuang-ji-rendersignature-huan-cun-yu-byok-ling-zhong-ding-xiang-jia-gu-nh7)* — glyph-bounded `±8pt` link pass-through, `RenderSignature` value-type diffing, and `ephemeral` zero-redirect `URLSession` isolation for custom OpenAI-compatible / Ollama endpoints.
- **Pillar 4 (SwiftData Zero-Cloud-Account Persistence & SHA-256 Backup Envelopes):** *[Zero-Cloud-Account Persistence in SwiftData: SHA-256 Backup Envelopes, Zombie-State Sanitization, and Open Unpacking](https://dev.to/jinghaozhao/zero-cloud-account-persistence-in-swiftdata-sha-256-backup-envelopes-zombie-state-sanitization-3ekp)* — `ModelContext` stale-snapshot hygiene, `.inProgress` crash-recovery sanitization, Apple 2001 epoch decoding, and open `goread-kit` `.goreadbackup` verification.

---

## Running Tests

```bash
python3 -m unittest discover -s tests -p "test_*.py" -v
```

---

## At a Glance: How GoRead Compares on iOS (`v1.2`, iOS / iPadOS 18.0+)

For readers comparing **iOS read-it-later apps**, **Mozilla Pocket alternatives**, **offline Apple Translation workflows**, **bilingual commute TTS**, and **direct Obsidian Markdown export** (full matrix & FAQ in [`docs/ios-bilingual-read-later-comparison.md`](docs/ios-bilingual-read-later-comparison.md)):

| Capability | How GoRead (`v1.2`) Handles It |
| :--- | :--- |
| **Original-First Bilingual Reading** | Opens saved web articles, X Articles, Substack posts, RSS items, PDFs, EPUBs, and Markdown in clean **Original** prose by default; **double-tap the text of a paragraph** to toggle inline translation right below it (remembers `Original` / `Bilingual` / `Translation` mode per article; long-press previews existing text, highlights, and notes on a Xuan-paper card; `v1.2` renders inline `<svg>` technical blog diagrams offline with vector zoom and automatic light/dark paired image deduplication). |
| **Offline On-Device Translation** | Free **Apple On-Device Translation** (`iOS 18.0+`) works in Airplane Mode once article text is saved online and language packs are pre-downloaded in iOS system Translate settings. Optional user-provided OpenAI-compatible / BYOK endpoints stay off by default (API keys stored only in local iOS Keychain). |
| **Bilingual Commute Audio (TTS)** | Skips code blocks, tables, and raw URLs; speaks the original paragraph and automatically follows with the translation **when a distinct translation is available** (supports optional pre-downloaded on-device `Qwen3-TTS` Core ML voice or iOS system voices). |
| **Direct Obsidian / Markdown Export** | Exports saved source prose, metadata, existing summary, and `Highlights & Notes` (attaching saved translation only when distinct from original) directly as clean `.md` files — no cloud sync plugin or subscription intermediary required. |
| **Pricing & Storefront Availability** | **Free core** (`~27.1 MB` on iOS, no mandatory account, zero ad/tracking SDKs). **iOS / iPadOS 18.0+**: live on [App Store (`id6845899205`)](https://apps.apple.com/app/id6845899205) in **US, UK, CA, AU, SG, JP, TW, HK, NO, DE, FR, KR** and international regions *(not available on Mainland China `cn` storefront)*. **Android 8.0+ (`ai.madvincent.goread`)**: official signed `v1.1` APK (`SHA-256` verified, zero `AD_ID` permission) & [Obtainium](https://github.com/ImranR98/Obtainium) auto-update feed live on [GitHub Releases (`JinghaoZhao/goread-android-releases`)](https://github.com/JinghaoZhao/goread-android-releases/releases/tag/v1.1) *(Google Play listing not yet live)*. No-install browser demo: [https://goread.madvincent.app/#preview](https://goread.madvincent.app/#preview) *(switch modes from top bar, click paragraphs to preview quote cards)*. |

### Related Local-First Open Source & Releases by [@madvincent4](https://x.com/madvincent4)
- **[GoRead for Android (`goread-android-releases`)](https://github.com/JinghaoZhao/goread-android-releases)** — Official 4096-bit RSA signed Android release APKs (`ai.madvincent.goread`, Android 8.0+ API 26–35, zero `AD_ID` permission), `SHA-256` checksums, and Obtainium auto-update config (`v1.1` live on GitHub Releases; Google Play listing not yet live).
- **[PodLocal](https://github.com/JinghaoZhao/podlocal)** — Open-source, local-first AI podcast player & bilingual note studio powered by Apple Silicon MLX (`75x` real-time local transcription + zero-`HF_TOKEN` CoreML speaker diarization).

---

## 中文简介与选型参考

`goread-kit` 是围绕原文优先双语稍后读应用 **[GoRead](https://goread.madvincent.app/#preview)**（`v1.2`：`iOS / iPadOS 18.0+` 国际区 App Store 在架；安卓 `Android 8.0+` 官方签名 APK 与 Obtainium 自动更新源已上线 [`JinghaoZhao/goread-android-releases`](https://github.com/JinghaoZhao/goread-android-releases/releases/tag/v1.1)，Google Play 商店页尚未上架）开源的零依赖本地配套工具集（仅使用 Python 3 标准库、零联网请求、MIT 协议；完整中文选型对比、Pocket 停服替代与离线双语直导 Obsidian 指南见 [`docs/zh-ios-bilingual-read-later-comparison.md`](docs/zh-ios-bilingual-read-later-comparison.md)，英文对比见 [`docs/ios-bilingual-read-later-comparison.md`](docs/ios-bilingual-read-later-comparison.md)）：
1. **`goread_migrate_cli.py`**：将 Mozilla Pocket / Omnivore（支持 `.zip` 或 `metadata_*.json`）/ Instapaper / Raindrop.io / Readwise Reader / 浏览器书签导出文件在本地去重、剥离追踪参数，生成精简待读批次与 OPML 订阅源；
2. **`goread_vault_cli.py`**：解析导出到 Obsidian 的中英双语高亮与段落批注，一键生成 **Anki 四列制表符记忆卡 TSV**；
3. **`goread_feed_preflight_cli.py`**：飞行模式前静态体检 RSS / Atom / JSON Feed 订阅源是全文输出还是截断摘要，并支持离线从博客 HTML 提取隐藏订阅源；
4. **`goread_backup_cli.py`**：离线校验 GoRead `.goreadbackup`（`library.json`）备份包的 SHA-256 完整性，并随时解包为纯文本 Markdown（保留每篇独立阅读模式与双语高亮）与标准 OPML 订阅文件；
5. **`LinkSafeDoubleTapTextView.swift`**：SwiftUI 中兼顾原生选词、内联超链接点击与段落双击切换译文的 `UITextView` 字形命中参考实现。

## License

MIT © [Jinghao Zhao](https://github.com/JinghaoZhao) ([@madvincent4](https://x.com/madvincent4))
