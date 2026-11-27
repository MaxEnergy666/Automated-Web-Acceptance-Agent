# P4｜事项管理练习站的 RAG 设计与实测

2026-11-27 · 开发集 · 与 P3 共用操作权限和独立验收器

RAG 给执行者查操作说明，例如组合筛选后翻页是否保留条件、提交后怎样找到刚创建的事项。模型读到说明后，仍需实际观察和操作当前页面，交给原验收程序核对。

## 资料与索引

| 环节 | 本项目的实现 |
| --- | --- |
| 来源 | 七份经审核的正常站说明，涵盖新建、修改、筛选、翻页、术语、版本和会话恢复；来源对应页面和正常功能 |
| 白名单 | 只读取独立目录清单明确列出且审核通过的 Markdown。同目录约束及符号链接检查限制入库范围。开发对照用的过期、异站和冲突资料单独存放 |
| 切分 | 按 Markdown 标题、段落和连续列表切分。同标题下相邻段落合并至约 440 字符，单段最多 600 字符。规则和例外留在同一片段 |
| 向量模型 | `BAAI/bge-small-zh-v1.5`，512 维、约 95 MB。本机 CPU 运行 FastEmbed 和固定版本的 ONNX 权重。查询带中文检索指令，文档输入为标题及正文。索引与查询均使用同一模型版本 |
| 资料标识 | 每段记录文档编号、文档版本、适用站点版本、生效日期、权限、来源、起止行号和内容校验值。以快照编号和片段编号定位历史引用 |

[运行资料清单](../rag_corpus/manifest.json) · [切分实现](../src/acceptance_fixture/rag_corpus.py) · [向量模型卡](https://huggingface.co/BAAI/bge-small-zh-v1.5) · [使用的 ONNX 版本](https://huggingface.co/Qdrant/bge-small-zh-v1.5/tree/46fbe35fd4374a00fee7de77dfddaeb6dd6a2c59) · [FastEmbed](https://qdrant.tech/documentation/embeddings/fastembed/)

## 检索如何选资料

```mermaid
flowchart LR
    A["审核后的 Markdown"] --> B["带版本和来源的片段"]
    B --> D["本机 Qdrant 向量索引"]
    B --> E["jieba + BM25 关键词索引"]
    Q["问题 + 已冻结的资料快照"] --> F["按站点、版本、权限、生效时间筛选"]
    F --> D
    F --> E
    D --> G["按名次合并与冲突检查"]
    E --> G
    G --> H["带引用的资料 / 无适用资料 / 冲突"]
    H --> I["DeepSeek 选择下一步操作或回答"]
    I --> J["执行网页操作后独立验收"]
```

同一个筛选范围用于两条检索路径。向量路径在 Qdrant 本地持久化目录中按余弦相似度查询，入选线为 0.49。关键词路径以 jieba 做中文分词，保留路径和错误编号，再由 BM25 打分。关键词候选至少命中两个不同词，或准确匹配路径、编号等标识。查询中的明确标识若在适用资料中缺失，则返回无适用资料。每条路径先取最多 10 个候选。融合按倒数排名加和，公式为 `sum(1 / (60 + rank))`，最多放入 4 段资料。查询缓存以快照、筛选范围、模型、索引版本、检索方式和规范化查询为键。命中有未解决冲突的同主题来源时，不向生成端提供其中任何一条作为答案。

[检索与融合实现](../src/acceptance_fixture/rag_index.py) · [快照和缓存实现](../src/acceptance_fixture/rag.py) · [Qdrant 本地模式](https://github.com/qdrant/qdrant-client) · [BM25S](https://github.com/xhluca/bm25s)

## 模型怎样使用资料

- 网页验收运行中，Agent 遇到不熟悉的术语或操作时，可以调用 `lookup`。控制端将入选片段、来源和引用送给 DeepSeek。候选排名和实际送入模型的引用写入 `retrieval.json`，并可在验收报告里打开。每次运行最多查两次，模型调用和浏览器限制沿用 P3。生成结果是下一步操作或交验，操作权限由程序逐项检查。
- 单独回答问题时，`rag-answer` 只让 DeepSeek 从返回的片段中选一到两句原文。程序逐条确认引用有效、引文确实出现在对应片段里。没有适用资料或存在冲突时，直接返回该状态。输出记录模型用量和来源。引文校验可证明来源及字面一致，答案是否充分另由开发问题的人工标注抽查。

[网页 Agent](../src/acceptance_fixture/agent.py) · [检索反馈](../src/acceptance_fixture/rag_integration.py) · [引用核验](../src/acceptance_fixture/rag_answer.py)

## 更新、下架和撤回

新资料先在临时目录构建和核对两种索引，再切换当前快照。构建失败保留原快照。普通下架通过新快照实现，旧报告仍保留原引用。权限撤回可禁止一个快照，或禁止包含指定文档版本的相关快照。新运行和复跑在打开快照时检查撤回状态；已运行任务在检索与执行检查点复查，收到已撤回状态就结束。当前的撤回操作保留历史审计材料，适用于仍允许保留历史记录的资料。

## 可复核的检索实测

同一组问题使用真实 512 维向量和本机持久索引。主集合有 12 条有资料的问题及 3 条无答案问题。补充问题有 3 条正例和 2 条无答案，检验另一组措辞。命中表示前 4 段至少含一段人工标注支持资料，召回率对每题应查到的资料份额取平均。

| 检索方式 | 主集合首位命中 | 主集合前四命中 | 主集合前四平均召回 | 补充正例前四命中 | 无答案正确拒答 |
| --- | --- | --- | --- | --- | --- |
| 向量 | 11/12 | 12/12 | 95.83% | 2/3 | 5/5 |
| BM25 | 10/12 | 12/12 | 100% | 3/3 | 5/5 |
| 混合 | 11/12 | 12/12 | 100% | 3/3 | 5/5 |

第一轮中，关键词根据一个泛用词把地质问题误匹配到操作资料。用词重合与相似度条件校准后复跑了原标注及补充问题。旧站点版本、其他站点、受限资料、未审核或将来生效的资料均做了三路过滤核对。另验证同主题冲突、向量已写入但后续构建异常、普通下架后保留历史、缓存命中后撤回、在途运行停止，以及禁止原内容重新发布。

[最初检索结果](../artifacts/p4/retrieval.dia6qhcg/relevance.json) · [主集合结果](../artifacts/p4/retrieval.rgd0fntl/relevance.json) · [补充问题](../artifacts/p4/retrieval.rgd0fntl/holdout.json) · [过滤与冲突](../artifacts/p4/retrieval.rgd0fntl/scope.json) · [快照切换与撤回](../artifacts/p4/retrieval.rgd0fntl/lifecycle.json)

浏览器走查核实了七份正常资料及其页面来源。白名单另用文件路径和符号链接测试，未列文件没有入库。[资料走查](../artifacts/p4/corpus-review.bbvojkck/review.json) · [白名单验证](../artifacts/p4/retrieval.rgd0fntl/allowlist.json)

## 实际生成与网页对照

DeepSeek 用同一任务输入、工具菜单、8 次调用上限、浏览器和独立验收器执行两组各三次。每次用新的测试记录。无资料组可提出同样的查询，只返回检索关闭状态。有资料组使用快照 `rag-6c64b5bfd632a580126cea15`。这里的完成是正常站正确通过或故障被独立检出。

| 开发场景 | 无资料完成情况及模型调用 | 有资料完成情况及模型调用 | 查到的帮助 |
| --- | --- | --- | --- |
| 简单新建 | 通过，5 次 | 通过，5 次 | 两组都直接操作，未查资料 |
| 组合筛选和翻页 | 到达第二页，8 次后未交验 | 到达第二页，8 次后未交验 | 有资料组收到翻页保留筛选条件的说明 |
| 网站提示已创建但未保存 | 操作未完成，7 次 | 按相同步骤触发网站故障，8 次，独立查询为零 | 有资料组拿到创建后的回看说明 |

这一批完成数为 1/3 和 2/3。前一批两组都是 2/3，并在筛选操作处用错工具。补充两组共用的公开按钮用法、校准检索后，用新运行复验。当前样本只支持把检索用于术语和操作核对。简单的新建流程无需增加查找。翻页虽然查对了资料，两组仍用完调用次数，未得到验收结论。

单独问答直接验证了资料怎样支持回答。问“组合筛选后，下一页会保留原先条件吗？”，DeepSeek 返回 `[paging@1:1]` 中的原句：“「下一页」和「上一页」移动到相邻页面，翻页会保留标题关键词、项目、状态和优先级等筛选条件。” 程序核对了原文和引用。六个网页结论也已从归档证据离线重算。[问答与引用](../artifacts/p4/live-answer-final.json) · [第一轮对照](../artifacts/p4/compare.22qouxaf/agent-comparison.json) · [最终对照](../artifacts/p4/compare.2p8yrkq9/agent-comparison.json) · [独立复核](../artifacts/p4/compare.2p8yrkq9/review.json) · [翻页报告](../artifacts/p4/compare.2p8yrkq9/3b53b4e3-3546-4f4b-8bc7-5739857bacbf/report.html)

最终全量本机检查 135 项通过，用时 159.73 秒，测试站已退出。全量检查在本机模拟模型应答，并使用真实浏览器和项目数据库。[最终回归批次](../artifacts/p4/run.EvPphxYq)

## 复现命令

在 WSL 项目目录并加载现有项目环境后执行：

```bash
source scripts/environment.sh
python3 scripts/install_p4_model.py
uv run --locked acceptance-fixture rag-build
uv run --locked acceptance-fixture rag-list
uv run --locked acceptance-fixture rag-search '翻到后面的一页时条件还会跟着走吗？'
uv run --locked acceptance-fixture rag-answer '组合筛选后，下一页会保留原先条件吗？'
uv run --locked python scripts/evaluate-p4-retrieval.py
bash scripts/verify-p23.sh --with-rag
```

练习站运行时，`run-agent DEV-03 --rag on` 开启查询资料，`run-agent DEV-03 --rag baseline` 用于同工具菜单的无资料对照。`python scripts/evaluate_p4_agent.py <快照编号>` 跑冻结的三组真实模型对照。单独回答和真实对照会调用已配置的 DeepSeek，并沿用单次 5 元的本机费用限制。

本机 WSL 下载模型超时，实测权重通过 Windows 下载后传到 WSL，并按固定校验值核对。复装时可从 Windows 运行 `py -3 scripts/install_p4_model.py --directory artifacts/p4/model-download`，再在 WSL 运行 `python3 scripts/install_p4_model.py --from-dir artifacts/p4/model-download`。[安装脚本](../scripts/install_p4_model.py)
