<h1 align="center">LingoLite</h1>
<p align="center"><strong>单词都认识，长句还是读不懂？划一下，直接在原句里读下去。</strong></p>
<p align="center">Windows 离线划词词典与英文阅读工具 · 适合雅思、考研英语与日常英文资料</p>
<p align="center">
  <a href="https://github.com/yummy-h0101/LingoLite/releases/latest/download/LingoLite-Windows-x64-Setup.exe"><strong>下载 Windows 安装包</strong></a>　·　
  <a href="#看一遍演示">看演示</a>　·　
  <a href="#从源码运行">从源码运行</a>　·　
  <a href="https://github.com/yummy-h0101/LingoLite/issues">反馈问题</a>
</p>

## 看一遍演示

**横屏演示 · 24 秒**　可在播放器打开声音，听操作与配乐的同步提示。

https://github.com/user-attachments/assets/5992cc3e-87ca-4469-8962-72b416f3cba4

<details>
<summary>看竖屏演示（22 秒）</summary>

https://github.com/user-attachments/assets/717c63ec-0342-41f8-bfe7-160ed43096a5

</details>

[下载横屏 MP4](https://github.com/yummy-h0101/LingoLite/releases/latest/download/LingoLite-Demo-Landscape-Rhythm.mp4) · [下载竖屏 MP4](https://github.com/yummy-h0101/LingoLite/releases/latest/download/LingoLite-Demo-Portrait-Rhythm.mp4)

## 你可以怎么用

### 读长句，先看主干和转折

划选一句英文，浮窗会保留原句。粗体标出主干，下划线标出连接词。点 `rule` 可以查看它在这句里的搭配 `rule out`，也可以拖选卡住的短语。需要确认全句时，点「中文译文」即可切换。

![英文阅读浮窗保留原句，标出主干及转折，并显示 rule out 的释义](docs/screenshots/reading-phrase.png)

### 查单词，也能顺着释义继续查

查 `apple` 时，浮窗会显示词库收录的音标、词性、释义、例句和来源。看到释义里的生词可以接着点，用 `Alt+←` 回到上一条。英英和英汉查词均可离线使用。

![单词浮窗显示 apple 的音标、英文释义、例句和词典来源](docs/screenshots/english-word.png)

### 收藏短语，复习时保留语境

用「＋」或 `Ctrl+S` 收藏当前短语和所在原句。之后在生词本里先读高亮的原句，想不起来再点「显示释义」。学习记录保存在本机。

![生词本显示收藏的 rule out 和所在原句，并提供显示释义按钮](docs/screenshots/vocabulary-review.png)

### 看设备手册时，核对术语和数值

同一句里的 `terminal` 可以分别指接线端子和航站楼。对于可检测到的数值、单位、否定或术语问题，离线译文会提醒回看原文。

![中文译文在同一句中分别显示接线端子 1 和机场 2 号航站楼](docs/screenshots/technical-translation.png)

## 下载与快速上手

| 版本 | 下载方式 | 适合场景 |
| --- | --- | --- |
| **英文阅读试用版** | [下载安装包 `LingoLite-Windows-x64-Setup.exe`](https://github.com/yummy-h0101/LingoLite/releases/latest/download/LingoLite-Windows-x64-Setup.exe) | 英英、英汉查词，原句点词，收藏复习，离线英译中 |
| 多语言便携版（v0.4.0） | [打开发布页下载 Windows x64 Portable ZIP](https://github.com/yummy-h0101/LingoLite/releases/tag/v0.4.0) | 中、日、德、英词典与扩展离线句子模型 |

1. Windows 10/11 x64 下载并双击 `Setup.exe`，安装完成后从开始菜单打开 LingoLite。便携版用户先完整解压，再打开 `LingoLite.exe`。
2. 在网页、文本型 PDF 或文档中选中一段可复制的英文。可开启自动划词，也可按 `Ctrl+Alt+E` 主动查询。
3. 浮窗里点词、看译文，或按 `Esc` 收起。遇到无法读取选区的应用，可以通过托盘菜单手动输入。扫描版 PDF 需先做文字识别。

基本查词、原句阅读和已内置模型支持的翻译均可离线使用，无需注册、付费 API 或本地大语言模型。可在设置中导入自备的 MDX 2.x / StarDict 词典。连贯英文解释等联网功能需要自己配置并开启句子服务。

安装包约 199 MB，目前未做代码签名，Windows 可能显示未知发布者。发布页提供 `SHA256SUMS.txt` 供下载后核对。 [版本说明](docs/V0.4.1.md) · [发布页](https://github.com/yummy-h0101/LingoLite/releases/latest)

## 从源码运行

LingoLite 使用 Python、PySide6、SQLite 和 Windows UI Automation。离线句子翻译使用 CTranslate2，英文结构分析使用 spaCy。

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

可按数据文档生成 SQLite 词库。也可以从已安装的同版程序复制 `_internal/lingolite/data` 中的 `*.sqlite3` 至源码的 `lingolite/data`。如需离线整句翻译，复制所需的 `models` 并安装 `requirements-sentences.txt`。如需英文结构分析，安装 `requirements-syntax.txt`。 [词典数据与构建](docs/DATA.md) · [应用和第三方对应源码](https://github.com/yummy-h0101/LingoLite/releases/latest)

```powershell
.\.venv\Scripts\python.exe -m lingolite
```

## 反馈与许可

试用时欢迎拿一篇你本来就要读的英文文章。反馈里写上阅读器、卡住的一步，以及可选的脱敏原句，能帮助我们复现问题。 [提交反馈](https://github.com/yummy-h0101/LingoLite/issues)

[MIT 许可](LICENSE) · [第三方许可和数据来源](THIRD_PARTY_NOTICES.md) · [阅读辅助设计](docs/reading-assistance.md) · [多语言版说明](docs/V0.4.0.md) · [架构说明](docs/ARCHITECTURE-v0.2.md)
