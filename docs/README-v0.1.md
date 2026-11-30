# LingoLite 0.1

Windows 优先的离线英语词典。**第一版即可用英语解释英语**，不需要账号、网络、GPU、本地模型或 API Key。

选中英语单词或短语 → `Ctrl+Alt+E` → 英文释义及可用例句 → 按需展开中文提示 → 保存当前义项。

## 已实现

- PySide6 / Qt Widgets 托盘程序，352 个逻辑像素宽的浮窗。
- 随包提供 **WordNet 3.0：147,306 个词头，117,659 个义项**；英文释义为真实词典数据。
- 原词优先、不规则词形及有词典依据的后缀还原，例如 `went → go`、`running → run`；保留歧义候选。
- 已收录短语的精确查询，例如 `take off`、`look up`、`ice cream`。
- 按义项切换英文释义、例句、同义词；有例句才显示。WordNet 的例句可能使用同一义项的同义词。
- CC-CEDICT 中文反向词条提示：81,303 个英语检索键；可随时展开，也可默认显示。
- Windows 全局可配置快捷键、优先通过 UI Automation 读取选区，剪贴板模拟复制回退、失败时手动输入。
- 原生非激活预览、点击后交互、固定窗口、收起、亮暗主题及屏幕边界定位。
- 保存当前词条及义项、生词本、JSON 导出、单条移除、删除全部学习数据、可关闭查询次数记录。
- 查询在工作线程执行，过期结果不覆盖新请求；关闭浮窗会清除原始输入。

**中文提示来自中文词典的英语释义反向索引，未与 WordNet 义项对齐。** 它是辅助参考，不应当作当前英文释义的准确中文翻译。英文仍是核心内容。

## 在本机立即运行

当前工作目录已准备虚拟环境与依赖，可以双击 **`启动LingoLite.cmd`**，或在 PowerShell 中运行：

```powershell
Set-Location 'F:\划词翻译'
.\.venv\Scripts\python.exe -m lingolite
```

首次启动会显示输入框，之后可使用系统托盘图标或快捷键打开。关闭浮窗不退出程序；右键托盘图标 → 退出，才会释放全局快捷键。

快捷键被其他程序占用时，仍可手动查词，并在设置中更换快捷键。

## 在另一台 Windows 电脑安装

建议 Windows 10/11 x64、Python 3.11+。本项目实际测试环境为 Windows 11 x64、Python 3.13.11、PySide6 Essentials 6.12.0。

```powershell
Set-Location 'F:\划词翻译'
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m lingolite
```

无需激活虚拟环境，也无需修改 PowerShell 执行策略。词库已包含在 `lingolite\data`，**安装依赖后，第一次启动即可断网查询**。

`pip install` 默认需要联网；完全离线安装需预先准备依赖 wheel：

```powershell
# 在相同 Windows x64 / 兼容 Python 环境的联网机器上准备：
python -m pip download -r requirements.txt -d wheelhouse

# 将项目和 wheelhouse 拷贝到离线机器，创建虚拟环境后：
.\.venv\Scripts\python.exe -m pip install --no-index --find-links .\wheelhouse -r requirements.txt
```

当前交付为源码、可运行环境和 `dist\lingolite-0.1.0-py3-none-any.whl` 安装包，尚未提供免 Python 的 EXE 安装包。wheel 包含两份离线词库和许可文件，安装时仍需 Python 与运行依赖。

## 使用

| 操作 | 方法 |
| --- | --- |
| 选区查词 | 先在其他应用选中英语，再按 `Ctrl+Alt+E` |
| 手动查词 | 点击托盘图标，在输入框输入并回车 |
| 查看其他义项 | 使用词性 / 义项下拉框 |
| 查看还原候选 | 有歧义时使用词条下拉框 |
| 查看中文 | 点击“中文提示”，或交互状态下 `Ctrl+H` |
| 查看同义词、更多例句和来源 | 点击“更多” |
| 保存当前义项 | 点击“保存”，或交互状态下 `Ctrl+S` |
| 关闭 | 交互状态下 `Esc`，或点击 ×；再次按全局热键也可收起 |
| 保留浮窗 | 点击“固定” |
| 修改热键、解释方式或主题 | “设置” |
| 查看或导出生词 | “生词本” |

快捷键预览尽量保留原应用焦点；点击浮窗后进入交互状态。预览状态下 Esc 不会被全局拦截；可以重复热键收起。普通交互窗口失焦后会收起，固定后保留。非激活预览通过重复热键或 × 关闭。

## 数据与隐私

- 应用运行路径中没有联网客户端、云 Provider、遥测或后台更新器。
- 词典只读，用户数据独立存储，默认位置由 Qt 的 `AppLocalDataLocation` 决定，通常为 `%LOCALAPPDATA%\LingoLite\LingoLite`。
- 如需便携用户目录：`python -m lingolite --data-dir .\my-user-data`。
- 默认可记录规范化词头的查询计数；设置中可关闭。不会将查询次数自动视为掌握。
- 生词仅保存规范化词头、当前义项、来源及时间，不保存原始选句或周边文本。
- 导出 JSON 包括生词、学习记录及学习偏好。生词本中的清除操作删除生词与学习记录，保留应用设置。
- SQLite 设置了 `secure_delete`，清空学习数据后执行 `VACUUM`；这不承诺删除磁盘备份或系统副本。
- 同一用户目录只运行一个实例；可以通过不同 `--data-dir` 启动测试实例，但热键仍可能冲突。

**取词顺序：** 优先尝试 Windows UI Automation TextPattern，只读当前选区，不读全文，跳过可识别的受保护输入区域；在后台线程执行，等待上限 1.2 秒。接口明确不可用时再尝试剪贴板；超时则直接回退手动输入。若目标接口持续挂起，不重复创建无限线程，后续提示手动输入。

**剪贴板边界：** 回退时程序先保存可安全恢复的格式，再模拟复制，并检查变更后读取文本。只在剪贴板未再次变化时恢复，避免覆盖更新的复制内容。碰到不支持的特殊格式会直接退回手动输入，不先清空剪贴板。可能含有 CF_BITMAP / OLE / 私有格式的剪贴板属于回退场景。

模拟复制可能受到目标程序、权限、终端快捷键和复制策略影响。Windows 剪贴板历史、云同步及第三方剪贴板工具由系统或其他软件控制，应用不能保证其不记录模拟复制的选区。不要将“本程序不上传”理解为对其他程序的保证。

## 测试与测量

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe scripts\benchmark.py

# 无需 Qt 的离线命令行查询（JSON）：
.\.venv\Scripts\python.exe -m lingolite --cli 'went'

# 保存实际 Qt 渲染截图并退出：
.\.venv\Scripts\python.exe -m lingolite --lookup 'curious' --smoke-test .\artifacts\popup.png --data-dir .\artifacts\smoke-user
```

受限环境如临时目录不可写，可将 `$env:TEMP` / `$env:TMP` 指向项目中的 `.tmp`，并给 pytest 指定 `--basetemp .tmp\pytest-local`。正常安装不需要此设置。

自动测试对核心流程禁用 Python socket 连接，覆盖真实词库、词形、短语、义项、中文缺失、持久化、导出删除、剪贴板失败及窗口定位。Windows 手工清单和实测限制见 [docs/ACCEPTANCE.md](docs/ACCEPTANCE.md)，性能记录见 [docs/BENCHMARKS.md](docs/BENCHMARKS.md)。

## 当前边界

- 第一版固定为英语查词、中文辅助；没有中文到英文查询或整句翻译。
- 不做上下文词义消歧、释义简化、CEFR 自动生成、语音、OCR 或自动弹出。
- WordNet 不是完整的英语学习词典，部分释义较难，音标、惯用搭配及例句覆盖不完整。
- 中文反向提示可能包含多义、较少用词及不适合当前义项的候选。
- 未实现完整的 L0–L3 学习产品、自动熟悉度调整、复习计划；纯 Python 规则与组合逻辑已独立并有测试。
- 未接入 OpenAI、Ollama、llama.cpp 或 Argos；未来按能力引入，现阶段没有需要配置的模型服务。
- 暂不承诺管理员程序、游戏、安全桌面及所有 PDF / 终端 / 浏览器都支持取词。
- 尚未完成多台硬件、全部缩放比例、屏幕阅读器、长期运行及安装包兼容验证。

## 维护与扩展

- 架构与风险：[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)
- 数据来源、许可与重建：[docs/DATA.md](docs/DATA.md)
- 后续模型与训练边界：[docs/ROADMAP.md](docs/ROADMAP.md)

应用代码使用 MIT 许可；WordNet、CC-CEDICT 和 PySide6 / Qt 依其各自许可分发，详见 [LICENSE](LICENSE)、[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) 与随包许可文件。

