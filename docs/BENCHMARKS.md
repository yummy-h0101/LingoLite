# 实测性能

测量时间：2026-11-10（Asia/Shanghai）。原始记录：`artifacts/benchmark-native.json`。

环境：Windows 11 build 26200 x64；Python 3.13.11；PySide6 Essentials 6.12.0；AMD64 Family 25 Model 80、16 个逻辑 CPU、15.86 GiB RAM。未安装或加载推理模型，词典查询使用 SQLite / CPU。

| 指标 | 本机实际结果 |
| --- | --- |
| 两份词典数据库 | WordNet 28,524,544 字节 + 中文提示 16,842,752 字节，合计约 43.27 MiB |
| 查询中位数 | 2.166 ms |
| 查询 P95 | 4.701 ms |
| 查询最大值 | 10.598 ms |
| GUI 从进程启动至截图及退出 | 1,359.16 / 1,393.21 / 1,403.74 ms |
| GUI 应用内启动至截图时点 | 1,135.10 / 1,169.18 / 1,185.24 ms |
| 查询完成后等待 3 秒的空闲 RSS | 133.55 MiB（启动器及子进程合计） |
| 空闲采样时本进程树 INET 连接数 | 0 |

查询测试：8 个输入重复 30 次，共 240 次，覆盖普通词、词形、短语和未收录词；每次新建只读数据库连接。文件系统已经预热，不能将其当成冷盘结果。

启动测试：原生 Qt 平台渲染实际浮窗并保存 PNG，连续运行 3 次。包含人为的 **350 ms 布局稳定计时器**；进程墙钟时间还包含解释器启动、PNG 编码和退出。smoke 模式跳过热键与托盘，因此不是完整冷启动 SLA，也没有通过直接减去 350 ms 伪造“启动成绩”。

内存：独立普通 GUI 进程，查询 curious 后等待 3 秒，求启动器及所有子进程 RSS 总和，共享内存可能被重复计算。不是 Windows Private Working Set，也未测长期峰值。

0 个连接只是单一时点采样；它不等于抓包审计。核心测试会阻止 Python socket 连接；应用模块没有网络 Provider。系统剪贴板同步不属于本进程的联网行为。

早期在沙盒中运行时，网络连接表读取被执行环境阻止，该次测量未列为成功数据。此表来自之后原生环境成功运行的记录。

复现：

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe scripts\benchmark.py --output .\artifacts\benchmark.json
```

PySide6 的实际空闲占用仍有优化空间。下一步先分析 Python / Qt 的常驻开销、窗口布局和 SQLite 查询，再决定是否缩减依赖或调整打包；目前不承诺“几十 MB”内存目标。

