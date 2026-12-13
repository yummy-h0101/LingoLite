<h1 align="center">读见 · RibbonRead</h1>

<p align="center">读雅思、考研英语或英文资料，遇到卡住的长句，就在原句旁查清楚。</p>
<p align="center">
  <a href="https://github.com/yummy-h0101/LingoLite/releases/latest/download/LingoLite-Windows-x64-Setup.exe"><strong>免费试用 Windows 版</strong></a>　·　
  <a href="#看一遍演示">看演示</a>　·　
  <a href="#告诉我哪一步卡住了">给作者反馈</a>
</p>
<p align="center"><sub>Windows 10/11 x64 · 本地查词与离线英译中 · MIT 开源</sub></p>

<p align="center"><img src="docs/brand/readme-hero.png" alt="读见 · RibbonRead。在原句旁查释义，接着读。" width="100%" /></p>

从 0.4.5 起，RibbonRead 使用透明底的单色划词标志，浅色界面用纯黑，深色界面用浅灰蓝。浮窗用琥珀色标出正在查看的原文，用青绿色卡片承载释义。

## 看一遍演示

复制一句、切出去翻译，回来还要找刚才读到哪。先看读见怎么在原句旁查词，再一起做 **2003 年考研英语阅读 Text 2 第 47 题**。

> Hearing allegations of cruelty to animals in research settings, many are perplexed that anyone would deliberately harm an animal.

主干是 `many are perplexed`。如果卡在最后这个词，点 ▶ 看怎么用浮窗查清楚，再回到四个选项作答。 [真题与解析](https://cs.xhd.cn/info/kyztk/933631.html)

https://github.com/user-attachments/assets/b9860b74-38fb-4215-a5d5-00633c760121

<details>
<summary>看手机竖屏版</summary>

https://github.com/user-attachments/assets/af947640-5c3f-4fb3-a158-2e6a7374f055

</details>

## 卡在哪，就查哪

| 读到这一刻 | 在浮窗里怎么做 |
| --- | --- |
| 词都认识，长句连不起来 | 划选整句。先沿粗体读主干，再看下划线标出的转折或连接词。 |
| 只卡在 `rule out` 这样的搭配 | 在原句里点词或选中短语，直接看词义。想核对全句时，再切「中文译文」。 |
| 这句想留到下次复习 | 用「＋」或 `Ctrl+S` 收藏短语和所在原句。生词本先给出原句，按需揭晓释义。 |

<p align="center"><img src="docs/screenshots/vocabulary-review.png" alt="生词本保留 rule out 所在的原句，并提供显示释义按钮。" width="760" /></p>

<details>
<summary>再看两个场景：单词查义和技术资料</summary>

查 `apple` 时，词库收录的音标、释义、例句和来源会出现在同一张卡片。点释义里的英文可继续查，用 `Alt+←` 返回。

![apple 的音标、释义、例句和来源](docs/screenshots/english-word.png)

读设备手册时，译文会提醒核对能检测到的数值、单位、否定或术语问题。

![在一句话中区分接线端子与航站楼](docs/screenshots/technical-translation.png)

</details>

## 拿一篇正在读的英文，试 5 分钟

1. 下载 [Windows 安装包](https://github.com/yummy-h0101/LingoLite/releases/latest/download/LingoLite-Windows-x64-Setup.exe)，双击安装，从开始菜单打开「读见 · RibbonRead」。
2. 在网页、文本型 PDF 或文档里选中一句可复制的英文，按 `Ctrl+Alt+E`。
3. 先查你卡住的词，读完再决定要不要看译文或收藏。如果应用取不到选区，可通过托盘菜单手动输入。

从旧版 LingoLite 升级时，退出旧版后在原安装位置覆盖安装。读见沿用既有安装身份和用户数据路径，学习记录、设置和自定义词典继续使用。便携版升级时，保留原目录中的 `portable.flag` 和 `UserData`。

内置英英、英汉词库和英译中模型。基本查词、原句阅读与英译中可以离线使用，无需注册。安装包约 199 MB，目前未做代码签名，Windows 可能显示未知发布者。 [发布页和 SHA-256 校验值](https://github.com/yummy-h0101/LingoLite/releases/latest)

需要日语、德语等更多内置资源时，可使用 [v0.4.0 多语言便携版](https://github.com/yummy-h0101/LingoLite/releases/tag/v0.4.0)。文本型 PDF 需要能选中原文，扫描版 PDF 需要先识别文字。

## 告诉我哪一步卡住了

试完只要告诉我两件事：**你在哪个阅读器里用的，哪一步帮你读下去了或反而卡住了。** 如果方便，可以附一句脱敏例句。我会用这些场景安排后续修复和改进。

[填写试用反馈](https://github.com/yummy-h0101/LingoLite/issues/new?template=reading-feedback.yml) · [看看已有反馈](https://github.com/yummy-h0101/LingoLite/issues)

## 开源与构建

读见使用 Python、PySide6、SQLite 和 Windows UI Automation。离线句子翻译使用 CTranslate2，英文结构分析使用 spaCy。设置里可导入自备的 MDX 2.x / StarDict 词典，联网句子服务需自行配置并开启。

<details>
<summary>从源码运行</summary>

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

按数据文档生成 SQLite 词库，或从同版安装目录复制 `_internal/lingolite/data` 中的 `*.sqlite3` 到源码的 `lingolite/data`。要运行离线整句翻译，复制所需的 `models` 并安装 `requirements-sentences.txt`。要启用英文结构分析，安装 `requirements-syntax.txt`。 [词典数据与构建](docs/DATA.md)

```powershell
.\.venv\Scripts\python.exe -m lingolite
```

</details>

[MIT 许可](LICENSE) · [第三方许可](THIRD_PARTY_NOTICES.md) · [应用与第三方对应源码](https://github.com/yummy-h0101/LingoLite/releases/latest) · [架构说明](docs/ARCHITECTURE-v0.2.md)
