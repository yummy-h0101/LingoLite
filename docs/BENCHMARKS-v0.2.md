# 0.2 实测性能

日期：2026-11-11（Asia/Shanghai），Windows 11 build 26200、Python 3.13.11、16 个逻辑 CPU、15.86 GiB RAM。原始结果：`artifacts/benchmark-v02.json`、`artifacts/benchmark-sentences-v02.json`。

## 核心查词与 GUI

| 指标 | 当前机器实测 |
| --- | --- |
| 词典查询中位数 / P95 | 2.452 / 5.255 ms |
| 样本数 | 240 次，8 个普通词 / 词形 / 短语 / 未命中输入重复 |
| 进程启动至截图并退出 | 1,945.48 / 1,514.57 / 1,527.19 ms |
| 应用内启动至截图时点 | 1,544.62 / 1,252.33 / 1,239.08 ms |
| curious 默认义项卡片 | 308 × 158 个逻辑像素 |
| 查词后等待 3 秒的 GUI 进程树 RSS | 145.50 MiB |
| 采样时本进程树 INET 连接数 | 0 |

启动测量包含人为 **350 ms 稳定计时器**；墙钟还含解释器启动、截图编码与退出。smoke 模式跳过原生钩子和托盘；空闲内存来自普通 GUI 进程，包含钩子和类型预热。文件系统已预热，不代表冷盘 SLA。

RSS 合计启动器与子进程，共享页可能重复计算；不是 Private Working Set。0 个连接是单一时点，不等于持续抓包审计。核心应用没有云端请求路径。

## 可选句子引擎

此表使用独立命令行进程，先加载翻译器，再加载语法器，**不是 GUI 总内存**：

| 引擎 | 首次调用 | 后续 5 次中位数 | 累计进程 RSS |
| --- | --- | --- | --- |
| 加载前 | — | — | 25.59 MiB |
| 英译中 CPU int8 | 393.01 ms | 56.03 ms | 212.92 MiB |
| 再加载英文语法阅读辅助 | 2,566.70 ms | 35.15 ms | 309.25 MiB |

样本：Although it was raining, she went for a walk. 文件缓存可能已预热，单一短句不代表所有文本性能。句子功能确实增加内存；没有把它宣传成 ftop 在 Apple Silicon 上的几十 MB 占用。单词查词不加载这些引擎，隐藏时没有后台推理。

复现：

```powershell
.\.venv\Scripts\python.exe scripts\benchmark.py --output .\artifacts\benchmark-v02.json
.\.venv\Scripts\python.exe scripts\benchmark_sentences.py
```

