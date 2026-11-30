# LingoLite 小型独立质量评测规范

日期：2026-11-15。需求 **LQ01–LQ05**；关联 `docs/TEST_PLAN_20261115.md` 第 7 节、C02/C18/C22、审核 A08。数据集版本：**LL-LQ-PILOT-1**。

## 1. 范围与独立性

本轮交付固定评测集、六维评分规则、无网络采集工具、逐项评分和失败清单。不修改产品代码、词库、模型、启动配置或用户数据。

计划中的 120 条是后续目标。本轮先建立 **36 条分层样本 + 2 条缺词控制**的试点评测：功能词、词形、短语、多义词、否定、条件、数值、单位、惯用表达各 4 条。20 条词典样本有 18 个不同查询字符串；bank、charge 各有两种语境。16 条整句样本独立测试离线翻译。同词不同语境按样本计，不把它们当成独立词头覆盖。

输入、语境和参考标准由 Codex 在本轮原创生成，不摘录外部语料，不读取用户文档。它们是**助手生成的合成评测材料**，不是词典原文，也不是经外部语言教师审核的金标准。任务授权本地创建与使用；原创贡献沿用项目 MIT 条款，不能因此改变第三方词典的许可。数据集没有对外公开或上传。

先冻结输入和期望信息，再采集输出；没有根据命中情况修改样本。该集合仅供评测，不进入训练、提示示例或调参。历史工程测试及提示词中常用的 hello/went/take off 等不作为本轮成功样本。不能证明样本与预训练语料完全无重叠。样本作者和本轮唯一评者都是 Codex，存在相关偏差；尚无独立人工盲评。

## 2. 需求与验收

| ID | 交付与可观察条件 |
| --- | --- |
| LQ01 | 固定 JSON 样本有来源/授权、语言方向、难度、语境、参考、关键保留点；九类均有样本 |
| LQ02 | 词典输出保存原始 sense ID、来源及本地行定位；生成翻译单独标注，生成参考和语境不混入词典例句 |
| LQ03 | 六维分别打分；缺词、能力未执行、未评分分别保留；错误计数有分母，禁止补零制造通过 |
| LQ04 | 相同输入与契约才能比较；绑定运行快照与评分文件，保留失败项；实际不同版本比较未执行则明确记录 |
| LQ05 | 基线报告给出产品建议、实际验证、未执行项、剩余风险；不把工程测试/字符串指标当整体语言质量 |

## 3. 样本结构

规范文件是 [lexical-pilot-v1.json](lexical-pilot-v1.json)。`source_registry` 存作者、生成来源、授权状态、许可文件和核查限制；`defaults` 对每一条继承 `source_id`、源语言 en、目标学习者 B1、难度估计依据及参考生成来源。每条仍显式保存难度和期望信息，不能只给来源一个空 URL。

| 字段 | 含义 |
| --- | --- |
| id / stratum / task | 固定 ID、主分层、dictionary 或 sentence；跨类现象另用 critical_tags 标记 |
| input / context | 实际选词或整句；词典 context 仅供评阅，当前接口没有接收它，采集时不偷偷传入 |
| difficulty | 助手估计 A1–B2，非正式 CEFR 测定；缺词控制为 N/A |
| expected_lemmas | 可接受的还原词头/保留歧义；多项不是“全部都正确”的消歧标签 |
| must_preserve / reference | 多个必须保留的语义点及原创参考；允许正确的其他表达，不以逐字匹配裁决 |
| expect_missing | 仅两个合成控制为 true；正常词条缺失仍算覆盖失败 |
| critical_tags | 否定、条件、数字、单位的交叉标签；统计主分层不重复计样本 |

语言方向由固定契约按 task 展开：dictionary → `dictionary_en`（en→en）、`dictionary_zh`（en→zh）；sentence → `translation_zh`（en→zh）、`explanation_en`（en→en）。共 76 个样本/方向项。中文通道是 `LocalDictionary.lookup_languages` 的独立双语查询，**不等于 GUI 辅助按钮路径**。英文项不把 entry.chinese_hints 当成已对齐的中文释义，快照有意省略这个未评分字段。

## 4. 评分表

每个已返回且经过评阅的输出分别给 1–5 整数分，5 最好。六项均保存；未执行、未评阅、缺词和错误输出留空，不用 0。均分仅描述已返回子集，必须同时报告未命中分母。**不计算跨能力综合分，不用英汉难度分与英英难度分排名。**

| 维度 / CSV 列 | 1 分 | 3 分 | 5 分 |
| --- | --- | --- | --- |
| 忠实度 faithfulness | 核心含义错误或与目标语境无关 | 大意部分可用，有明显偏移 | 当前主输出准确保留该语境的核心含义 |
| 自然度 naturalness | 难以理解或明显错误 | 可理解但生硬 | 目标语言表达自然；允许词典的短语式表达 |
| 完整性 completeness | 核心信息缺失 | 保留部分关键点 | 在该能力边界内保留所需含义/词形/约束 |
| 逻辑 logic | 极性、条件、比较、角色或事实关系错误 | 有歧义或词性/关系说明不足 | 原有范围、角色和逻辑一致，未额外断言事实 |
| 难度匹配 difficulty | 对假设学习者难以理解/易误学 | 有部分难词或复杂结构 | 便于 B1 读者理解；中文项评中文辅助可读性，非中文 CEFR |
| 教学帮助 teaching | 容易误导理解或学习 | 有基础帮助，缺少重要用法线索 | 清楚帮助理解目标用法，已有例句/说明确实相关且可追溯 |

2/4 分为相邻等级之间。词典按默认首词头/首义及其原库首例评主展示；还原关系和其他候选中的显著错误也记录。完整性不要求词典翻译整句；教学帮助不要求翻译器额外生成解释。没有例句不是自动失败，也不能填造例句。这里只检查引擎字段，未验证 GUI 截断后的文本。

两列语境诊断必须与质量分并存：

- `context_sense_present`：全部候选中是否存在目标义，yes / no / uncertain。
- `primary_context_fit`：首义能否明确适配该语境；合并了多种竞争义项的整行通常为 uncertain，不能计为明确消歧。对于整句通道为 not_applicable。

这些是候选召回和主展示的诊断；输入未包含语境时，低分不能当成“已有上下文消歧能力坏了”。同一名词行里同时有“银行、堤、岸”只说明候选存在。`bank`/`charge` 两种语境返回同样结果更不能算两次消歧成功。

## 5. 严重错误与统计

`serious_errors` 可多选，用 `|` 分隔：

- `negation_reversal`：肯否/否定范围实质反转，包括“并非全都”变“全都不”。
- `number_change`：数值、小数、百分数、符号、上下界或起止方向实质改变/丢失；数字出现但归属错误也计。
- `unit_change`：单位或量纲实质改变/丢失；正确等价换算允许，必须核算。
- `condition_reversal`：必要/充分条件、unless 方向或假设关系反转。
- `unsupported_fact`：无依据增加事实、错误词形关系或对关键物理量作无依据解释。本轮 IN03 的 worse→good 和 UN01 的“相差”使用此标记。

普通首义不适合给定语境时记录质量/语境问题，不自动算成极性反转。多个严重标签的输出在“严重错误输出数”里只计一次，另分别计每类；同一词条的两个方向可能重复暴露同一根因，必须另报去重样本数。

交叉标签分母：整句否定 8、数字 9、单位 4、条件 4（允许重叠），全体整句 16。没有经过语言评阅的通道严重错误数为 null，而非 0。自动数字/单位检查只是辅助警告，不能代替上述语义评阅。候选门槛可设严重错误为 0；本轮未达到这个小集门槛，也不据此作整版发布结论。

失败清单保留：非预期缺词、运行错误、任一维 ≤2、明确缺目标义或严重错误。主义不贴合但仍可理解的其他项依然完整保存在评分表，不能用失败清单代替全量记录。

## 6. 采集、来源和授权边界

工具：[scripts/evaluate_lexicon.py](../../scripts/evaluate_lexicon.py)，只查询项目捆绑 SQLite 的只读连接，用户导入配置为空，临时目录独立。不初始化 UserStore，不读用户配置/密钥，不接触剪贴板、热键、自启动、其他应用。不调用下载器、远端 provider 或本地 LLM。

默认只采集词典；显式 `--include-local-translation` 才调用项目已存在的 `models/en-zh`，CPU int8。该参数没有安装/下载行为。环境缺少可选依赖时采集可能直接失败；引擎拒绝某个样本时保留 error 和异常类型，都不静默更换引擎。生成式解释固定记未执行；原句点词阅读不冒充生成解释。

采集阻止 Python socket connect/connect_ex/create_connection/getaddrinfo。此限制加上检查到的本地代码路径是本轮证据，**不等于原生 DLL/全进程持续网络审计**。本轮没有发起服务连接。采集前后核对输入哈希，已有输出目录拒绝覆盖。

`run.json` 保留样本、真实返回/缺词状态、词头/义项/原库例句、来源、行定位，记录源码、五份词库、manifest、可选模型全部文件 SHA-256、应用/运行时/Python 版本和配置。`sense_traces` 对照实际数据库行核对定义及原库例句；中文 ECDICT 分行记录完整 translation 原行和 term，不声称与英文义项对齐。可追溯表示定位正确，**不保证内容正确**。

许可必须与输出一起保留：WordNet → `lingolite/data/licenses/WordNet-LICENSE.txt`；Simple English → `Simple-English-NOTICE.txt`、`CC-BY-SA-4.0.txt`；ECDICT → `ECDICT-LICENSE.txt`；WikDict → `WikDict-NOTICE.txt`、`CC-BY-SA-4.0.txt`；若回退 CC-CEDICT → `CC-CEDICT-HEADER.txt` 和同一 CC BY-SA 许可。作者、快照、转换与来源见项目 `docs/DATA.md`、两个 manifest 和 `THIRD_PARTY_NOTICES.md`。本轮仅核对本地声明，没有重新联网审核所有上游权利。

原库定义/例句保持原样、沿用各自许可；输出中的离线翻译标记为 Argos/CTranslate2 生成，模型作者及 CC BY 4.0 通知见 `models/en-zh/README.md` 和 `CC-BY-4.0.txt`，不能把模型输出当词典原文。参考标准/语境的 AI 来源与这两类分开记录。

## 7. 复现、比较与留档

```powershell
.\.venv\Scripts\python.exe -X utf8 scripts\evaluate_lexicon.py capture --output artifacts\lexical-pilot-candidate-UNIQUE
# 可选：仅使用已有本地 CPU 模型
.\.venv\Scripts\python.exe -X utf8 scripts\evaluate_lexicon.py capture --output artifacts\lexical-pilot-local-UNIQUE --include-local-translation
# 先逐行填写 reviews.csv，再统计；生成模板本身不等于已评分
.\.venv\Scripts\python.exe -X utf8 scripts\evaluate_lexicon.py summarize artifacts\lexical-pilot-local-UNIQUE
.\.venv\Scripts\python.exe -X utf8 scripts\evaluate_lexicon.py compare artifacts\BASELINE artifacts\CANDIDATE
```

每个目录有冻结 `suite.json`、不可覆盖的 `run.json`、可填评分表 `reviews.csv` 和 `review-binding.json`。评分绑定运行文件哈希；统计输出记录评分表哈希。漏掉失败/未执行行、重复行、对未评项打分或替换运行快照均拒绝统计。比较要求 suite SHA-256、评测契约和全部样本/通道键相同；修改数据集须升版本，不能删失败样本后继续用旧名比较。源码/数据/配置差异在两个快照中披露；配置不同只能叫配置比较。

本轮先运行当前 0.4.0 基线。另一次同配置重复采集用来确认运行可复现，**不是旧版对新版比较**。真正跨产品版本的语言质量比较未执行。未来候选版本复用本 JSON，不回填或改写本轮结果；最好以匿名 A/B 输出交给至少两名语言评者，保留分歧及裁决。对这份已公开给实现者的集合只报回归表现，之后新增独立保留集。
