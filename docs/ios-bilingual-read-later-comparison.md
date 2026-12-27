# iOS Bilingual Read-Later, Offline Apple Translation & Audio TTS — Technical Comparison & FAQ

*Last verified: December 2026 (`GoRead v1.1` on iOS / iPadOS 18.0+)*

> **Disambiguation note (Mozilla Pocket vs. Travel Translators):**  
> This guide covers **read-it-later (RIL) and RSS reading apps for iPhone and iPad** — tools used after **Mozilla Pocket** shut down to save long-form web essays, Substack newsletters, technical blogs, and RSS feeds for offline reading in a second language. It does **not** cover two-way conversational travel translator apps (such as Google Translate's split-screen conversation mode, Microsoft Translator, or Naver Papago).

---

## 1. Why Bilingual Long-Form Readers Struggle with Traditional Tools

People who read English or foreign-language engineering blogs, research essays, and Substack columns in a second language usually hit one of three trade-offs on iOS:

1. **Traditional Read-It-Later Apps (`GoodLinks`, `Instapaper`, `Safari Reading List`)**: Excellent clean-text extraction and offline caching, **but monolingual by design**. Checking a dense paragraph requires selecting text and opening the iOS system Translate sheet one pop-up at a time, or running full-page browser translation online (which replaces the author's original phrasing across the entire article).
2. **Side-by-Side Language-Learner Apps (`Bilingual Reader: Side by Side`, `SmartBook`, `Readlate`)**: Built around displaying every sentence or paragraph in two languages simultaneously. Great for graded textbooks and EPUB study, **but visually noisy for fluent/intermediate readers** who can read 85–90% of an essay in the original language and only want translation help on 2 or 3 idiomatic paragraphs.
3. **Cloud Knowledge Suites (`Readwise Reader`, `Matter`) & Mobile Vault Workflows (`Obsidian Web Clipper`, `Voicepaper`)**: Powerful cross-platform ecosystems, **but either require recurring cloud subscriptions (`$8–$10/mo`), rely on intermediary sync plugins to reach a local Obsidian vault, or separate web capture, paragraph translation, commute audio, and Markdown export across multiple apps**.

---

## 2. Side-by-Side Architectural Comparison (iOS / iPadOS, Dec 2026)

Every tool below excels at a distinct workflow. Choose based on the devices you use and how much translation scaffolding you want on screen:

| Dimension | **GoRead (`v1.1`)** | **GoodLinks** | **Readwise Reader** | **Voicepaper** | **Feedglot** | **Obsidian Web Clipper + Plugins** |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Primary Reading Layout** | **Original-first per article**: opens clean original prose by default; double-tap the text of a paragraph (or use paragraph menu) to toggle inline translation right below it; remembers `Original` / `Bilingual` / `Translation` mode per article | Clean monolingual reader (uses iOS system text-selection Translate pop-up) | Monolingual reader + Ghostreader AI prompts / document summary | Text & document reader optimized for TTS playback + bulk/multilingual translation | Bilingual RSS reader (title/summary or full-article dual view) | Raw Markdown note inside Obsidian mobile app |
| **Offline Translation Engine** | **Apple On-Device Translation** (`iOS 18.0+`, free once language packs are pre-downloaded in iOS Translate settings); optional user-configured OpenAI-compatible / BYOK endpoints (off by default) | Via iOS system selection sheet (`Apple Translate`) | Cloud LLM (`Ghostreader`) | Cloud AI + system translation | Built-in translation (full-article translation in Pro tier) | Requires third-party community AI plugins + API keys |
| **Bilingual Commute Audio (TTS)** | **Paragraph-alternating audio**: skips code blocks/tables; reads original paragraph, then reads translation **when a distinct saved translation exists**; supports optional on-device `Qwen3-TTS` Core ML voice (with pre-downloaded weights) or iOS system voices | iOS system Speak Selection / Accessibility | High-quality cloud neural TTS (monolingual stream) | Strong multilingual TTS with automatic language switching | Not primary focus | Requires mobile TTS community plugins or iOS Accessibility Speak Screen |
| **Direct Obsidian / Markdown Export** | **Native Markdown file export** (no sync plugin needed): exports saved original text, metadata, existing summary, and `Highlights & Notes` (attaching saved translation **only when it differs from original**) | Custom Markdown / URL scheme export actions | Official cloud sync plugin into Obsidian | File provider / iCloud folder access | Standard share sheet | Direct clip into vault (full web page as Markdown) |
| **RSS / Atom / JSON Feed & OPML** | Built-in (`Feeds -> Subscribe` auto-tries `/feed`; OPML import; processes first 15 items per refresh; adopts inline prose when `>= 200` translatable chars, respects paywalls) | Built-in local RSS / Atom support | Full cloud RSS & newsletter inbox | Manual URL / file import | Built-in bilingual RSS | Via external RSS-to-Markdown tools |
| **Best Where Competitor Wins** | Best when you want **original-first iPhone/iPad reading + selective paragraph double-tap translation + bilingual commute audio + clean Markdown export** with zero subscription | **Wins on native macOS app**, one-time purchase, and deep Shortcuts / AppleScript automation | **Wins on cross-platform cloud sync** (Web, iOS, Android, Kindle, PDF/EPUB annotation) | **Wins on dedicated voice-first study lists** and iCloud text-file listening | **Wins if you only want a dedicated bilingual RSS ticker** on newest OS (`iOS 26.0+`) | **Wins on desktop browser clipping** directly into an existing PKM graph |
| **OS Requirement & Pricing** | **`iOS / iPadOS 18.0+`** (`~26.9 MB`, free on-device Apple Translation) + **`Android 8.0+`** signed `v1.1` APK & Obtainium feed via [GitHub Releases](https://github.com/JinghaoZhao/goread-android-releases/releases/tag/v1.1) *(Google Play not yet live)* · **Free core** (no mandatory account) | iOS / iPadOS / macOS · One-time paid purchase | Web / iOS / Android · Paid subscription (`~$7.99–$9.99/mo` billed annually) | iOS / iPadOS · Freemium + subscription | `iOS 26.0+` · Freemium + Pro | Free Clipper + Obsidian Sync or iCloud |

---

## 3. Frequently Asked Buyer & Workflow Questions (FAQ)

### Q1. How do I migrate unread articles from Mozilla Pocket, Instapaper, or Readwise Reader without importing 3,000 dead links?
Use [`cli/goread_migrate_cli.py`](../cli/goread_migrate_cli.py) in this repository locally (Python 3.9+ standard library, zero network calls):
- It parses Pocket HTML/CSV exports, Instapaper CSV, Readwise Reader CSV, or browser bookmarks HTML, strips tracking parameters (`utm_*`, `fbclid`, `gclid`), excludes already-archived rows, and outputs a small batch of unread URLs (default `--limit 10`) plus an inferred **OPML 2.0** feed list so you actually finish reading what you import.

### Q2. Do I have to translate the entire article at once in GoRead?
No. Every newly saved article opens in **Original** mode by default so your eyes stay on the author's real prose. When you hit a dense paragraph, **double-tap the text of that paragraph** (or open its paragraph context menu) to reveal its translation directly underneath. Double-tap again to collapse it. Inline hyperlinks remain tappable as normal links (see [`swift/LinkSafeDoubleTapTextView.swift`](../swift/LinkSafeDoubleTapTextView.swift) for the TextKit glyph hit-testing implementation).  
*(Note: In GoRead `v1.1`, long-pressing a paragraph opens a Xuan-paper preview card showing existing text, highlights, and notes. On the no-install [web interactive preview](https://goread.madvincent.app/#preview), use the top mode toggle bar to switch modes and click a paragraph to preview quote cards.)*

### Q3. Does offline translation genuinely work in Airplane Mode on a flight?
Yes, **provided three prerequisites are completed while you still have Wi-Fi**:
1. Save the full article text into GoRead while online (for Substack or RSS feeds, scroll to the final paragraph before takeoff to confirm the feed delivered full prose rather than a `200+` character public teaser — GoRead never bypasses publisher paywalls).
2. In GoRead (`Settings -> AI Models & Translation -> Translation Service`), select **`Apple Translation (On-Device)`**.
3. Pre-download both the source and target offline language packs in iOS system Translate settings (`Settings -> Apps -> Translate -> Languages`).
- **Pre-flight verification tip:** Because GoRead caches already-translated paragraphs locally by `(paragraph Markdown, target language)`, turn on Airplane Mode, disable Wi-Fi, and double-tap a **brand-new paragraph you have never translated before** to verify your offline language pack is active.

### Q4. Why not just use Safari's built-in Page Translation and Reading List?
Safari supports online webpage translation and Reading List offline page saving. GoRead is designed for readers who **do not want full-page translation replacing the original text**: you keep clean, distraction-free original typography by default, reveal single-paragraph translations offline via Apple's on-device framework only where needed, listen to alternating bilingual paragraph audio on commutes, and export clean Markdown highlights directly to Obsidian.

### Q5. How does bilingual commute audio handle code blocks, URLs, and untranslated paragraphs?
GoRead's audio pipeline automatically skips code blocks, tables, and uncaptioned images, and strips raw URLs/citation noise so TTS prosody stays natural. After reading an original paragraph aloud, it speaks the translation **only when a readable translation distinct from the original is available** — it never reads the same monolingual paragraph twice. You can use iOS system voices immediately or download the optional on-device `Qwen3-TTS` Core ML model (architecture details: *[Running On-Device Qwen3-TTS in an iOS Bilingual Reader: Core ML GPU Exclusion, URL Prosody Stripping, and a 300 MB PCM Cache](https://dev.to/jinghaozhao/running-on-device-qwen3-tts-in-an-ios-bilingual-reader-core-ml-gpu-exclusion-url-prosody-4m2m)*).

### Q6. Where is GoRead available, and can I try the workflow without installing?
- **Browser Interactive Preview (no install):** [https://goread.madvincent.app/#preview](https://goread.madvincent.app/#preview)
- **App Store (`GoRead: Bilingual Read Later`, `id6845899205`):** [https://apps.apple.com/app/id6845899205](https://apps.apple.com/app/id6845899205) — Free on iPhone and iPad (`iOS / iPadOS 18.0+`) across **US, UK, CA, AU, SG, JP, TW, HK, NO, DE, FR, KR** and international storefronts. *(Not available on the Mainland China `cn` App Store.)*
- **Android Signed APK & Obtainium Auto-Update Feed (`v1.1`, `ai.madvincent.goread`):** [https://github.com/JinghaoZhao/goread-android-releases/releases/tag/v1.1](https://github.com/JinghaoZhao/goread-android-releases/releases/tag/v1.1) — Supports `Android 8.0+` (API 26–35) with 4096-bit RSA release signing, `SHA-256` checksum verification, [`obtainium-config.json`](https://github.com/JinghaoZhao/goread-android-releases), and zero `AD_ID` permission *(direct GitHub Releases / Obtainium channel live now; Google Play Store listing is not yet live; note that Apple On-Device Translation and Core ML `Qwen3-TTS` above apply specifically to the iOS/iPadOS build)*.
- **Open-Source Companion Tools (MIT):** [https://github.com/JinghaoZhao/goread-kit](https://github.com/JinghaoZhao/goread-kit)

---

## 4. 中文选型速查（面向北美 / 英加澳新 / 日 / 台港及海外华语读者）

> **完整中文横向对比与 Pocket 停服迁移 / Obsidian 离线双语 FAQ 专页**：[`docs/zh-ios-bilingual-read-later-comparison.md`](zh-ios-bilingual-read-later-comparison.md)

- **核心差异**：多数稍后读（如 GoodLinks、Instapaper）只有纯原文，查长难句得反复框选调系统翻译弹窗；而传统双语学习软件默认满屏铺满译文，视觉干扰太重。**GoRead (`v1.1`, iOS/iPadOS 18.0+)** 默认以干净的**「原文模式」**打开英文长文、Substack 或 RSS，读顺时不打扰，卡住时**轻点该段非链接文字两下**就在正下方展开译文（提前在 iOS 系统翻译设置下好离线语言包后，端侧 `Apple Translation` 飞行模式可用且完全免费）。
- **四大环节原生打通**：Safari 分享保存 / RSS & OPML 订阅 → 原文优先按段双击双语对照 → 通勤逐段听读（跳过代码块，有异文译文时自动接读，支持端侧 `Qwen3-TTS` 或系统语音）→ 原生导出干净 Markdown + 差异双语摘录至 **Obsidian**（配合本仓库 `goread_vault_cli.py` 一键转 **Anki** 四列制表符记忆卡）。
- **免安装网页试读与上架范围**：可直接在浏览器打开 [https://goread.madvincent.app/#preview](https://goread.madvincent.app/#preview) 体验阅读模式切换与摘录卡预览；App Store 已在美、英、加、澳、新、日、台、港、挪、德、法、韩等国际区免费在架（[https://apps.apple.com/app/id6845899205](https://apps.apple.com/app/id6845899205)，**中国大陆 `cn` 区未上架**）。
