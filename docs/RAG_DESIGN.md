# P4｜事项管理练习站的 RAG 设计与实测

2026-11-26 · 开发集 · 与 P3 共用操作权限和独立验收器

RAG 给执行者查操作说明，例如组合筛选后翻页是否保留条件、提交后怎样找到刚创建的事项。模型读到说明后，仍需实际观察和操作当前页面，交给原验收程序核对。

## 资料与索引

| 环节 | 本项目的实现 |
| --- | --- |
| 来源 | 七份经审核的正常站说明，涵盖新建、修改、筛选、翻页、术语、版本和会话恢复；来源对应页面和正常功能 |
| 白名单 | 只读取独立目录清单明确列出且审核通过的 Markdown。同目录约束及符号链接检查限制入库范围。开发对照用的过期、异站和冲突资料单独存放 |
| 切分 | 按 Markdown 标题、段落和连续列表切分。同标题下相邻段落合并至约 440 字符，单段最多 600 字符。规则和例外留在同一片段 |
| 向量模型 | `BAAI/bge-small-zh-v1.5`，512 维。本机 CPU 运行 FastEmbed 的 ONNX 权重。查询带中文检索指令，文档输入为标题及正文 |
| 资料标识 | 每段记录文档编号、文档版本、适用站点版本、生效日期、权限、来源、起止行号和内容校验值。以快照编号和片段编号定位历史引用 |

[运行资料清单](../rag_corpus/manifest.json) · [切分实现](../src/acceptance_fixture/rag_corpus.py) · [向量模型卡](https://huggingface.co/BAAI/bge-small-zh-v1.5) · [FastEmbed](https://qdrant.tech/documentation/embeddings/fastembed/)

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

同一个筛选范围用于两条检索路径。向量路径在 Qdrant 本地持久化目录中按余弦相似度查询。关键词路径以 jieba 做中文分词，保留路径和错误编号，再由 BM25 打分。每条路径先取最多 10 个候选。融合按倒数排名加和，公式为 `sum(1 / (60 + rank))`，最多放入 4 段资料。查询缓存以快照、筛选范围、模型、索引版本、检索方式和规范化查询为键。没有达到条件的资料时返回无适用资料。命中有未解决冲突的同主题来源时，不向生成端提供其中任何一条作为答案。

[检索与融合实现](../src/acceptance_fixture/rag_index.py) · [快照和缓存实现](../src/acceptance_fixture/rag.py) · [Qdrant 本地模式](https://github.com/qdrant/qdrant-client) · [BM25S](https://github.com/xhluca/bm25s)

## 模型怎样使用资料

- 网页验收运行中，Agent 遇到不熟悉的术语或操作时，可以调用 `lookup`。控制端将入选片段、来源和引用送给 DeepSeek。候选排名和实际送入模型的引用写入 `retrieval.json`，并可在验收报告里打开。每次运行最多查两次，模型调用和浏览器限制沿用 P3。生成结果是下一步操作或交验，操作权限由程序逐项检查。
- 单独回答问题时，`rag-answer` 只让 DeepSeek 从返回的片段中选一到两句原文。程序逐条确认引用有效、引文确实出现在对应片段里。没有适用资料或存在冲突时，直接返回该状态。输出记录模型用量和来源。

[网页 Agent](../src/acceptance_fixture/agent.py) · [检索反馈](../src/acceptance_fixture/rag_integration.py) · [引用核验](../src/acceptance_fixture/rag_answer.py)

## 更新、下架和撤回

新资料先在临时目录构建和核对两种索引，再切换当前快照。构建失败保留原快照。普通下架通过新快照实现，旧报告仍保留原引用。权限撤回可禁止一个快照，或禁止包含指定文档版本的相关快照。新运行和复跑在打开快照时检查撤回状态；已运行任务在检索与执行检查点复查，收到已撤回状态就结束。当前的撤回操作保留历史审计材料，适用于仍允许保留历史记录的资料。

## 复现命令

在 WSL 项目目录并加载现有项目环境后执行：

```bash
source scripts/environment.sh
uv run --locked acceptance-fixture rag-build
uv run --locked acceptance-fixture rag-list
uv run --locked acceptance-fixture rag-search '翻到后面的一页时条件还会跟着走吗？'
uv run --locked acceptance-fixture rag-answer '组合筛选后，下一页会保留原先条件吗？'
uv run --locked python scripts/evaluate-p4-retrieval.py
bash scripts/verify-p23.sh --with-rag
```

练习站运行时，`run-agent DEV-03 --rag on` 开启查询资料，`run-agent DEV-03 --rag baseline` 用于同工具菜单的无资料对照。`python scripts/evaluate_p4_agent.py <快照编号>` 跑冻结的三组真实模型对照。单独回答和真实对照会调用已配置的 DeepSeek，并沿用单次 5 元的本机费用限制。
