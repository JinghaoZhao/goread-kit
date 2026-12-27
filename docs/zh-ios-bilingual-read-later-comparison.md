# iOS 英文长文双语稍后读、端侧离线翻译与直导 Obsidian 横向对比（Pocket 停服替代选型与 FAQ）

*最后核验：2026 年 12 月（基于 `GoRead v1.1`，适用系统 `iOS / iPadOS 18.0+`）*

> **概念消歧说明（Mozilla Pocket 稍后读 vs. 随身对话翻译机）**：  
> 本文对比的是 **iPhone / iPad 上的「稍后读（Read-It-Later）」与 RSS 长文阅读应用**——即在 **Mozilla Pocket** 与 **Omnivore** 停服关闭后，用来收藏英文技术博客、Substack 专栏、行业研报与 RSS 订阅并在离线场景下做双语对照精读、通勤听读与导出 **Obsidian** 笔记的工具；**不包括**面对面口译或旅游对话翻译应用。
>
> *English version:* [`docs/ios-bilingual-read-later-comparison.md`](ios-bilingual-read-later-comparison.md)

---

## 一、为什么在 iPhone / iPad 上读英文长文，现有方案往往顾此失彼？

日常在 iOS 上跟进英文 AI 论文解读、硅谷科技长文与 Substack 时，读者通常会碰到三类工具取舍：

1. **传统纯单语稍后读（`Instapaper`、`GoodLinks`、`Matter`、`Safari 阅读列表`）**：正文提取干净、离线缓存扎实，**但界面设计默认纯单语**。遇到带多重限定词的长难句时，要么反复拖动手柄框选文字去点系统翻译弹窗，要么开启整页网页翻译把作者的英文原句彻底顶掉。
2. **浏览器插件实时双语（`Safari / Orion + 沉浸式翻译`）**：在线刷网页时双语排版直观，**但依赖实时联网调用翻译接口，不承担离线稍后读归档、通勤逐段双语播报与离线高亮批注直导本地 Obsidian 仓库的职责**；遇到满屏默认双语时，对原本能顺读八九成英文的读者也容易造成视线跳行。
3. **重型云端知识库或插件拼装流（`Readwise Reader`、`Obsidian Web Clipper + 社区翻译插件 + 快捷指令`）**：跨平台能力强，**但要么需要持续付费订阅（约 `$7.99–$9.99/月`），要么需要在手机端维护多套第三方翻译插件、云同步中转与 API Key**。

---

## 二、iOS 英文长文与双语稍后读方案横向对比表（2026 年 12 月）

下表客观列出各方案的真实定位与各自胜出场景，方便按自身设备栈与阅读习惯选型：

| 对比维度 | **GoRead (`v1.1`)** | **Instapaper / GoodLinks** | **Readwise Reader** | **Matter** | **Safari + 沉浸式翻译** | **Obsidian Web Clipper + 插件** |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **默认阅读排布** | **按篇记忆、默认「原文模式」**：新存文章默认先看干净英文原文；遇到卡壳段落在**非链接文字上轻点两下**（或用段落菜单）就地展开/收起译文，段内超链接照常单击打开；按篇独立记忆 `原文 / 双语 / 译文` 模式（`v1.1` 长按段落可弹出宣纸预览卡查看已有文本、高亮与批注） | 纯单语纯净排版（需框选文字调 iOS 系统翻译弹窗） | 单语排版 + 云端 `Ghostreader` AI 问答与全文摘要 | 现代单语排版，聚焦音频朗读与通讯订阅 | 浏览器内整页实时双语对照 | 直接在 Obsidian 移动端阅读原始 Markdown 笔记 |
| **离线端侧翻译能力** | **原生支持免费 `Apple 端侧翻译`（`iOS 18.0+`）**：联网存好正文并在 iOS 系统「翻译」App 提前下好离线语言包后，**飞行模式断网可直接按段翻译未读段落**；可选配自定义 OpenAI 兼容 / BYOK 接口（默认关闭，API Key 仅存本机 Keychain） | 需手动框选单句调系统离线词典/系统翻译面板 | 依赖云端大模型联网生成 | 无原生离线段落双语对照 | 依赖在线浏览器与实时翻译网络请求 | 需自行配置社区翻译插件与接口密钥，或靠快捷指令预先拼接 |
| **通勤双语听读（TTS）** | **逐段交替播报**：自动跳过代码块、表格与裸 URL；先读原文段落，**当该段存在不同于原文的可读译文时自动接读译文**（支持可选预下载端侧 `Qwen3-TTS` Core ML 语音或 iOS 系统语音，支持锁屏控制） | iOS 系统朗读所选内容 | 高质量云端英文神经语音（单语流） | 强项为高质量英文自然语音单语跟读 | 依赖浏览器网页朗读 | 需额外安装移动端朗读插件或调系统屏幕朗读 |
| **直导 Obsidian / Markdown** | **原生导出 `.md` 文件（无需同步插件中转）**：直接导出已保存正文、元数据、已有摘要及 `Highlights & Notes`（**仅在译文与原文不同时附带已存译文**，配合本仓库 `goread_vault_cli.py` 一键转 **Anki** 四列记忆卡） | GoodLinks 支持自定义 Markdown 导出动作；Instapaper 偏网页归档 | 通过官方云端同步插件导入 Obsidian | 偏云端或第三方集成同步 | 需另配剪藏工具二次保存 | 直接将网页剪藏进本地或 iCloud 仓库 |
| **RSS / Atom / JSON Feed 与 OPML** | 内置订阅与 OPML 导入（每次刷新检查前 15 条；常规 RSS 内联可译正文 `>= 200` 字符直接采用，不足且允许后台抓取时尝试补抓原网页；严守付费墙边界不绕过） | GoodLinks 内置本地 RSS；Instapaper 聚焦单篇网页收藏 | 完整云端 RSS、Newsletter 邮箱与 EPUB/PDF | 支持 RSS 与作者追踪 | 无内置 RSS 离线阅读器 | 需借助外部 RSS 转 Markdown 工具 |
| **各方案最适合谁（各自优势）** | 适合追求**「默认纯原文专注精读 + 卡壳双击离线翻译 + 通勤双语听读 + 零插件直导 Obsidian」且免订阅**的 iPhone / iPad 读者 | **GoodLinks 胜在原生 macOS 客户端**、买断制与深度 Shortcuts 自动化；**Instapaper 胜在极简跨端网页收藏** | **胜在全平台云同步**（Web / iOS / Android / Kindle / PDF 重度批注体系） | **胜在纯英文高质量语音流跟读**与现代社交发现 | **胜在不存档、随开随看的临时网页浏览** | **胜在桌面端浏览器一键剪藏**直接入既有双链知识图谱 |
| **系统门槛与费用** | **`iOS / iPadOS 18.0+`**（约 `26.9 MB`，端侧 Apple 翻译免费）+ **`Android 8.0+`** 官方签名 APK 与 Obtainium 源（[GitHub Releases `v1.1`](https://github.com/JinghaoZhao/goread-android-releases/releases/tag/v1.1)，Google Play 尚未上架）· **核心阅读免费**（免注册账号，零广告追踪 SDK） | Instapaper 基础免费；GoodLinks 一次性买断 | 付费订阅制（年付折算约 `$7.99–$9.99/月`） | 免费增值 + 订阅制 | 基础免费 + AI 翻译配额制 | Clipper 免费（跨端同步视 iCloud / Obsidian Sync 而定） |

---

## 三、高频实操与迁移问题（FAQ）

### 1. Pocket 或 Instapaper 导出的几千条旧书签，怎么迁入才不会把新阅读器塞成「吃灰坟场」？
可直接在本地运行本开源仓库中的 [`cli/goread_migrate_cli.py`](../cli/goread_migrate_cli.py)（仅用 Python 3.9+ 标准库，全程零联网请求，默认 `--stats` 隐藏具体网址保护隐私）：
- 支持解析 **Mozilla Pocket**（`ril_export.html` 或 CSV）、**Instapaper** CSV、**Readwise Reader** CSV 与浏览器书签 HTML；
- 自动剥离 `utm_*`、`fbclid`、`gclid` 等追踪参数，排除已读/已归档条目，默认每次精选 **`10` 条**最新待读文章链接（`--limit 10`，建议首次先用 `3–5` 条试跑），并从高频域名自动推断生成一份干净的 **OPML 2.0** 订阅文件。

### 2. 飞机上开飞行模式真的能离线按段双语翻译吗？需要提前准备哪三步？
可以，但**必须在登机联网时先完成以下三项准备**：
1. **联网保存完整正文**：在有网时把文章存入 GoRead（若来自 Substack 或截断型 RSS，起飞前请滑到文末确认已抓到完整正文而非 `200+` 字公开导语；也可在本地用 [`cli/goread_feed_preflight_cli.py`](../cli/goread_feed_preflight_cli.py) 预先体检 OPML 订阅源）；
2. **切到端侧翻译引擎**：在 GoRead 的「设置 → AI 模型与翻译 → 翻译服务」中选定 **`Apple 翻译（设备端）`**；
3. **预下载系统离线语言包**：在 iOS 系统「设置 → App → 翻译 → 语言」中提前下载好原文与目标语言离线包。
- **起飞前自检小技巧**：由于 GoRead 会按 `段落 Markdown + 目标语言` 在本地缓存已译段落，建议开启飞行模式并关掉 Wi-Fi 后，找一段**从未翻译过的全新段落**轻点文字两下，确认离线语言包已真正就绪。

### 3. 为什么不默认把整篇文章全部翻成双语对照，而是坚持「默认原文、双击单段展开」？
很多技术与商业读者平时读八成以上英文段落并不费力，真正卡壳的往往只是两三处含多重否定、行业黑话或限定词（如 *may / unless / up to*）的句子。如果一打开就全屏铺满中文，视线会不自觉直接跳去扫中文，既丢了原文精确措辞，回翻上下文也要多滚一倍屏幕。按篇默认 `Original` 模式、只对卡住的段落双击展开译文（读懂再双击收起），能把译文还原成「按需脚手架」而非满屏干扰。底层手势隔离与防重绘实现详见：
- 英文 TextKit 架构篇：[*Designing an Original-First Bilingual Reader on iOS: Per-Article Mode State, Link-Safe Double-Tap, and Honest Feed/TTS Boundaries*](https://dev.to/jinghaozhao/designing-an-original-first-bilingual-reader-on-ios-per-article-mode-state-link-safe-double-tap-2l48)
- 英文端侧 Qwen3-TTS 与 Core ML 音频架构篇：[*Running On-Device Qwen3-TTS in an iOS Bilingual Reader: Core ML GPU Exclusion, URL Prosody Stripping, and a 300 MB PCM Cache*](https://dev.to/jinghaozhao/running-on-device-qwen3-tts-in-an-ios-bilingual-reader-core-ml-gpu-exclusion-url-prosody-4m2m)
- 中文 `UITextView` 手势隔离与 BYOK 零重定向安全加固篇：[《在 iOS 18+ 构建本地优先双语阅读器的四个客户端细节：UITextView 链接安全双击、RenderSignature 缓存与 BYOK 零重定向加固》](https://dev.to/jinghaozhao/zai-ios-18-gou-jian-ben-di-you-xian-shuang-yu-yue-du-qi-de-si-ge-ke-hu-duan-xi-jie-uitextview-lian-jie-an-quan-shuang-ji-rendersignature-huan-cun-yu-byok-ling-zhong-ding-xiang-jia-gu-nh7)

### 4. 导出到 Obsidian 的双语摘录怎么转成 Anki 抽认卡？
GoRead 导出的 Markdown 会保留干净的 `Highlights & Notes` 引用块与读者批注。直接在本仓库运行 [`cli/goread_vault_cli.py`](../cli/goread_vault_cli.py)：
```bash
python3 cli/goread_vault_cli.py \
  --vault ~/Obsidian/MyVault/GoRead \
  --candidate-bilingual \
  --anki-tsv > goread-anki-cards.tsv
```
即可流式输出 `Front / Back / Source / Tags` 四列制表符 TSV 文件（导入 Anki 前建议快速核对两段式单语引用与双语对照引用）。

### 5. 在哪里可以免安装体验或下载 GoRead？支持哪些 App Store 地区？
- **浏览器免安装互动试读**：[https://goread.madvincent.app/#preview](https://goread.madvincent.app/#preview)（网页预览支持通过顶部栏切换阅读模式、点击段落生成摘录卡；原生 iOS/iPadOS `v1.1` 支持段落非链接文字双击展开端侧译文与长按宣纸预览卡）
- **App Store 跨区下载（`id6845899205`）**：[https://apps.apple.com/app/id6845899205](https://apps.apple.com/app/id6845899205) — 已在美（`us`）、英（`gb`）、加（`ca`）、澳（`au`）、新（`sg`）、日（`jp`）、港（`hk`）、台（`tw`）、挪（`no`）、德（`de`）、法（`fr`）、韩（`kr`）等国际区免费上架（**注：中国大陆 `cn` 区 App Store 未上架**）。
- **Android 正式签名 APK 与 Obtainium 自动更新源（`v1.1`，包名 `ai.madvincent.goread`）**：[https://github.com/JinghaoZhao/goread-android-releases/releases/tag/v1.1](https://github.com/JinghaoZhao/goread-android-releases/releases/tag/v1.1) — 支持 `Android 8.0+`（API 26–35），提供官方 4096-bit 生产证书签名 APK、`SHA-256` 校验文件与 `obtainium-config.json`（无 `AD_ID` 广告标识权限；**当前仅通过 GitHub Releases / Obtainium 公开分发，Google Play 商店页尚未上架**；注：上文 Apple 设备端翻译与 Core ML `Qwen3-TTS` 仅适用于 iOS / iPadOS 端）。
- **开源本地配套工具库（MIT）**：[https://github.com/JinghaoZhao/goread-kit](https://github.com/JinghaoZhao/goread-kit)
