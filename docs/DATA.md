# 词典数据与可复现构建

应用自带数据库位于 `lingolite/data`，数据清单、下载 URL、版本和 SHA-256 见 `manifest.json`。

## WordNet

- 版本：Princeton WordNet 3.0。
- 归档：`data/wordnet.zip`，从 NLTK 数据镜像下载，保留原始 LICENSE。
- 许可：WordNet License，允许使用、修改和再分发，但保留声明与免责声明。
- 输出：`wordnet.sqlite3`，包含 senses、entries、forms。
- 147,306 个规范化词头，117,659 个 synset，206,941 条词头义项关系，6,053 条不规则词形关系。
- 不将语料词频顺序误称为针对当前上下文的正确词义。
- 例句沿用 synset 原始例句；可能使用该义项的其他同义词。
- 没有音标数据，不补造音标；没有例句时 UI 省略例句。

## 中文辅助

- 版本：MDBG CC-CEDICT，2026-11-10T08:36:22Z，原始 125,403 条。
- 原始归档：`data/cedict.txt.gz`。
- 许可：CC BY-SA 4.0；归档及修改生成的中文索引沿用该许可。
- 输出：`chinese_hints.sqlite3`，142,706 条关系，81,303 个规范化英语查询键。
- 转换：完整英语 gloss 及明确的分号分隔表达反向匹配简体中文词头，规范化大小写及空白，去除末尾标点和部分动词开头的 `to `。
- 保存 original_gloss，便于审计；未使用子串匹配或生成式翻译。
- 与 WordNet 义项没有自动对齐，因此在单独的提示区显示，并显式说明。

## 重建

```powershell
.\.venv\Scripts\python.exe scripts\build_dictionary.py
```

脚本只读项目自带归档、不联网；先检查归档 SHA-256，重新创建两份派生数据库并更新 manifest。原始数据和代码保留，可以重现中文索引的转换过程。数据源 URL 可能更新，但本地归档和锁定的校验值决定此版本的输入。

若替换语料，必须重新核查许可、版本、数据质量与权利来源，并审查后更新校验值。不要下载任意同名词典替代原始归档。未捆绑商业词典或 Tatoeba。

SQLite 文件的二进制字节可能因 SQLite 版本不同而变化；记录的输出校验值用于验证当前交付文件，不要求不同 SQLite 版本产生相同二进制。

## Simple English Wiktionary 学习补充词库

- 数据：Simple English Wiktionary 2026-10-02 dump，Kaikki / Wiktextract 于 2026-11-02 提取的原始 JSONL。
- 来源：https://kaikki.org/simplewiktionary/rawdata.html 。压缩原始档保留在 `data/simplewiktionary-20261002.jsonl.gz`，SHA-256 记录于 manifest。
- 许可：Simple English Wiktionary contributors，CC BY-SA 4.0；派生的独立数据库 `simple_english.sqlite3` 沿用此许可。原词条链接保存在每个义项的 source；贡献者见原页面历史页。完整声明在 `licenses/Simple-English-NOTICE.txt`。
- 转换：仅英语、纯文本释义与无引用来源字段的例句、显式词形索引；过滤词缀和只有词形引用的页面。25,005 个规范化词头、40,502 个义项、37,871 条词形关系。不要把这些数目与 WordNet 相加声称独立词头数。
- 备考阅读抽查后，校订了 `rule` 的首条释义和例句，以及 `local`、`model`、`policy`、`progress` 的已确认语病。校订条目保留原链接与义项 ID，并标明 LingoLite 校订。
- 默认优先显示常用词的简明学习释义，避免把 he / me 等先展示成缩写；WordNet 仍补充更多义项。可在设置中切换优先级。额外词形如 texted → text 能链接到补充词库中的动词。
- 有显式过去式映射时，taken / preferred 等不再先被形容词义项遮住；有独立名词或动词义项的 saw / found 保留歧义，不声称完成上下文消歧。
- 重建：`python scripts/build_learner_dictionary.py`（只重建补充词库），或运行完整 `scripts/build_dictionary.py`。脚本核验固定原始档，运行时无下载、无网络查询。
- 这是社区词库，释义、词性及提取数据可能有错误或遗漏，不等同于牛津、剑桥或朗文学习词典。

## ECDICT 直接英汉索引

- 来源：https://github.com/skywind3000/ECDICT ，2026-11-12 下载快照，上游声明 MIT；完整许可证保留于 ECDICT-LICENSE.txt。
- 固定原始 CSV 压缩包：data/ecdict-20261112.csv.gz。SHA-256：eff7be9cb29ebb96d079e61bbb5bc11c3981aebf8af6f003c5ed4fe95261eece。
- 输出：bilingual.sqlite3，770,238 个中文释义查询键，以及独立的 pronunciations 表，保留原始 phonetic 字段中的 218,065 个读音查询键。不使用该库中的英文定义或“Oxford 3000”标记冒充牛津词条。
- 音标：将源数据中的重音符号单引号 / 双引号、Cyrillic ә 和冒号分别规范为 ˈ / ˌ、ə 和 ː；不生成缺失读音，不推断英音 / 美音，也不按上下文选择多音词读音。显示读音对应当前词头；还原词形时对应还原后的词头。旧版数据库缺少 pronunciations 表时仍可正常查词。
- 改动：大小写和空白规范化；查询时可按 n/v/adj/adv 等可识别词性筛选原始行。该数据不与当前英文义项一一对齐，也不是自动语境消歧。未命中时才用旧反向 CC-CEDICT 索引。
- 重建：python scripts/build_bilingual_dictionary.py；固定原始档与脚本随便携包源代码提供。

## 用户自行导入的词库

MDX / StarDict 的私有索引只放在用户数据目录，按用户选择优先使用。导入时保留源词条的文本顺序，不执行脚本或加载外部资源；没有把出版社词条打入公共数据库或发布包。发布包里的 import-selfcheck.mdx 是原创自检样本，其生成方式在 tests/dictionary_fixtures.py。

