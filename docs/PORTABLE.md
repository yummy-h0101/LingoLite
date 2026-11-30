# Windows 免安装验证包

文件：`dist/LingoLite-0.3.7-Windows-x64-Portable.zip`。

完整解压后双击 `LingoLite.exe`。无需 Python 或 pip；保留 `_internal` 与 `models` 文件夹，不要只复制 EXE。测试目标为 Windows 10/11 x64。默认保持离线；整句联网翻译和英文解释需在设置中填写服务地址、模型和 API 密钥并开启。

`运行自检.cmd` 检查离线英英词典、词形与短语、英译中模型、英文语法阅读辅助、Qt 窗口、UI Automation 与原生事件钩子。报告与截图在解压目录生成，测试仅使用公开样本，不读取其他窗口或选区。

便携模式通过 `portable.flag` 启用，个人设置和生词在首次运行后保存在同目录的 `UserData`。发布 ZIP 不包含开发机器上的个人数据库、设置或测试报告。

## 构建

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-build.txt
.\.venv\Scripts\python.exe -m PyInstaller --noconfirm --distpath dist\windows-v037-build --workpath build\windows-v037-pyinstaller packaging\lingolite.spec
.\.venv\Scripts\python.exe scripts\assemble_portable.py
.\.venv\Scripts\python.exe scripts\zip_portable.py
```

构建前需准备 `models/en-zh`，以及 `packaging/vendor-sources` 中对应版本的 QtBase、QtSvg、PySide6 源码和 `packaging/licenses` 中的 LGPL/GPL 文本。对应源码与应用源码会打包到单独的 `LingoLite-0.3.7-Source-and-Licenses.zip`，与使用包在同一位置提供；使用包保留许可证和源码获取说明。

重新构建前必须确认输出目录为本项目指定的 `dist/windows-v037-build/LingoLite`，且不含用户数据。不要对运行过的用户副本执行覆盖式构建。

## 打包修正与验证

- 修正 Conda 构建环境带入的 ICU DLL 与 Windows ICU API 冲突；使用 Qt 预期的 Windows 系统 API。
- 显式附带 SentencePiece 的共享运行库，避免与 NumPy 的同名哈希 DLL 去重后漏打包。
- 自检中确认全部应用依赖来自压缩包内目录，启动进程的 PATH 仅保留 Windows 系统目录，同时移除 Python/Conda/虚拟环境变量。
- ZIP 完整性校验后解压到含中文及空格的新路径，再直接启动 EXE；验证脚本为 `scripts/validate_portable.py`，结果保存到 `artifacts/portable-validation-result.json`。
- 这是当前 Windows 机器上的隔离路径验证，不等同于另一台实体电脑或干净虚拟机的测试。浏览器 / PDF 的实际选区兼容性仍按原验收清单验证。

0.3.7 源码测试为 183 项通过，新增基础功能词、词形还原及句子模式切换检查，保留释义内连续点查与容量限制检查，另有真实 Word 选词、选句和空光标检查，以及 SumatraPDF 直接取词、真实桌面圆角像素与图片剪贴板恢复验证。独立 EXE 的 10 项离线自检及迁移验证以 `artifacts/portable-validation-result.json` 为准。联网真实服务质量仍需用户配置自己的密钥后实测；离线自检不代表联网质量验收。发布包校验值见同目录的 `.zip.sha256.txt`。

