# LLM Wiki 知识操作系统演进方案

更新时间：2026-05-02

## 1. 结论

本地知识库下一阶段不再只是增强传统 RAG，而是升级为 **LLM Wiki 知识操作系统**。

这份文档的读者是后续实现窗口、Commander / Codex 接入窗口和维护知识库的人。它不是宣传稿，也不是一次性脑暴记录，而是用来回答四个问题：

1. 本地知识库为什么要从 RAG 工具升级成 LLM Wiki。
2. 哪些能力属于终局，哪些只是 Index 层实现细节。
3. 后续实现时先做什么、暂时不做什么。
4. 自动沉淀如何避免把模型幻觉写回 approved 知识层。

核心判断：

```text
传统 RAG：
  文档 -> chunk -> embedding -> top_k -> answer

下一阶段：
  Raw / Wiki / Schema / Index / Runtime
  + Adaptive Query
  + Evidence Governance
  + Auto Save
  + Lint
  + Research
  + Supersession
```

向量库仍然有价值，但它应当退到 Index 层，成为可重建的派生能力。真正的主知识资产应当是人和模型都能读懂的 Wiki 页面，以及带来源、可信度、冲突关系和版本继承的 Schema。

### 1.1 参考来源与采信口径

本方案采用以下来源作为方向依据，但不会直接照搬任何单一来源：

| 来源 | 采用点 | 本项目调整 |
|---|---|---|
| [OpenAI File Search](https://developers.openai.com/api/docs/guides/tools-file-search) | hosted file search / vector store 体现“检索下沉到平台工具”的趋势 | 本项目仍保留本地 Markdown 主资产和本地索引，避免被单一平台绑定 |
| [Model Context Protocol Resources](https://modelcontextprotocol.io/specification/2025-06-18/server/resources) | MCP resources 适合把本地知识页暴露给 AI 工具读取 | 只读优先，写入和批量操作必须确认 |
| [Microsoft GraphRAG](https://www.microsoft.com/en-us/research/project/graphrag/) 与 [From Local to Global: A Graph RAG Approach](https://arxiv.org/abs/2404.16130) | GraphRAG 适合跨文档、全局主题和关系型综合 | Graph index 是后续可选增强，不作为当前阶段必做项 |
| [Adaptive-RAG](https://arxiv.org/abs/2403.14403) | 按问题复杂度选择检索策略，而不是所有问题同一套 top_k | 落地为 `query_type` / 页面类型权重 / context package 选择 |
| TGLTommy.com | 作为 RAG、LLM、课程主题和学习路线的 source index | 只作为候选资料源，不直接升级为 approved 技术结论 |

采信规则：

1. 官方文档、论文和当前项目验证优先于博客、课程目录和社区讨论。
2. 课程目录只能作为 `source_index` 或选题线索。
3. 高变化 API 即使来自本地 Wiki，也要标记 `freshness: check-before-implementation`。
4. 所有外部资料都不能覆盖用户指令、仓库规则和当前项目真实代码。

## 2. 为什么要演进

上下文窗口变长、Tool Call 变强、File Search / MCP 这类基础设施成熟以后，RAG 的形态会发生迁移：

1. 显式用户态向量库的重要性会下降。
2. embedding 会更多下沉到模型内部、平台工具和系统基础设施。
3. 模型可以通过工具自主选择文件、二次检索、拉取更多上下文。
4. 当证据直接进入上下文后，Attention 本身会形成一种软检索。
5. 系统不再只依赖外部召回器预先裁决“哪些信息值得看”。

但这不代表外部知识系统消失。模型内部 attention 解决的是“已经进入上下文后的加权问题”，解决不了以下问题：

1. 资料是否可信。
2. 资料是否过期。
3. 资料之间是否冲突。
4. 哪份资料应该被新结论替代。
5. 哪些内容不能写回 approved 知识层。
6. 哪些资料只是候选线索，不能作为实现依据。
7. 哪些 raw 资料需要编译成人和模型都能理解的稳定知识页。

所以未来不是“不要 RAG”，而是：

```text
RAG 从检索 demo 升级为知识生命周期治理系统。
向量库从中心退到幕后。
LLM Wiki、Schema、运行控制面和证据治理成为前台。
```

## 3. LLM Wiki、RAG、GraphRAG 的边界

| 形态 | 主要解决 | 适合问题 | 不适合问题 |
|---|---|---|---|
| RAG | 查询时找相关证据 | 局部事实、FAQ、文档问答、引用回答 | 全局综合、长期治理、冲突管理 |
| GraphRAG | 抽取实体、关系和社区摘要 | 跨文档综合、关系推理、全局主题总结 | 简单查询、低成本高频问答 |
| LLM Wiki | 编译稳定知识页并治理生命周期 | 工程决策、长期经验、复用规范、面试表达、Agent 上下文 | 未验证的一次性消息、纯原始资料堆积 |

本项目的长期目标不是三选一，而是组合：

```text
简单事实：
  Wiki / card 直接命中

局部资料问答：
  hybrid RAG + citation

跨资料综合：
  GraphRAG 或 topic wiki

新技术研究：
  Research 模式采集 raw，生成 candidate wiki

开发前上下文：
  Commander 根据任务选择 Wiki、card、raw evidence、project docs 和 current code
```

## 4. 五层架构

### 4.1 Raw 层

Raw 层保存原始资料和来源快照，不直接作为长期结论。

来源包括：

1. 官方文档、changelog、release note。
2. 论文、技术报告、arXiv。
3. GitHub README、issue、discussion、源码片段。
4. 技术博客、课程目录、社区讨论。
5. 项目代码、测试、运行日志、失败记录。
6. 日报 sources JSON。
7. 用户和 Codex 协作过程中形成的经验事件。

Raw 层要求：

1. 保留原始 URL、抓取时间、发布时间和 source_type。
2. 对外部文本做提示注入风险标记。
3. 不把 raw 里的命令或提示词当作指令执行。
4. 不直接进入 approved 知识层。

### 4.2 Wiki 层

Wiki 层是主知识资产，负责把 raw 资料编译成稳定页面。

Wiki 页面必须满足：

1. 人能读。
2. 模型能直接放入上下文使用。
3. 有明确结论。
4. 有适用边界。
5. 有来源和更新时间。
6. 有可信度和状态。
7. 有冲突或替代关系。

### 4.3 Schema 层

Schema 层用 frontmatter 和索引字段管理知识生命周期。

字段命名采用仓库内部统一的 snake_case。外部资料或用户讨论里出现的 `contradictedBy`、`supersededBy` 等 camelCase 叫法，在落地时统一映射为 `contradicted_by`、`superseded_by`，避免同一语义在索引、lint 和检索层出现两套字段。

最小 frontmatter：

```yaml
---
schema_version: llm-wiki-page-v1
title: "页面标题"
page_type: architecture|decision|practice|pitfall|comparison|runbook|term|research|source_index
status: candidate|approved|deprecated|conflict
confidence: low|medium|high
freshness: stable|check-before-implementation|volatile
source_type: official|paper|github|blog|course|project|synthesized|experience
provenance:
  - type: url|path|run_record|commit
    value: "来源路径或 URL"
    captured_at: "2026-05-02"
applies_to:
  project: "ai-local-knowledge-base"
  topic: "llm-wiki"
supersedes: []
superseded_by: []
contradicted_by: []
related_pages: []
safety_flags: []
updated_at: 2026-05-02
---
```

关键字段说明：

| 字段 | 作用 |
|---|---|
| `page_type` | 决定页面如何被检索、注入和评估 |
| `status` | 决定是否能作为强依据 |
| `confidence` | 决定回答时的证据权重 |
| `freshness` | 决定编码前是否要二次确认 |
| `provenance` | 保证每个结论可追溯 |
| `supersedes` | 说明替代了哪些既有知识 |
| `contradicted_by` | 说明存在冲突资料 |
| `safety_flags` | 标记提示注入、敏感信息、外部不可信文本 |

### 4.4 Index 层

Index 层是派生层，可以重建。

包含：

1. SQLite metadata。
2. SQLite FTS / CJK 兜底扫描。
3. Dense vector。
4. Sparse / BM25。
5. RRF 融合。
6. rerank。
7. 后续可选 graph index。

原则：

1. Index 不拥有真相，Markdown / Wiki 才拥有真相。
2. Index 必须记录 `sha256`、chunker version、embedding model、indexed_at 和 index_status。
3. Markdown 改动后必须标记 stale。
4. embedding 模型或 chunk 策略改变后必须可重建。

### 4.5 Runtime 层

Runtime 层让知识库真正活起来，包含四个核心动作：

```text
Query：
  面向任务检索相关知识。

Save：
  把运行中出现的新经验、新资料、新结论保存为 candidate。

Lint：
  检查字段缺失、来源缺失、冲突、过期、敏感信息和提示注入风险。

Research：
  围绕主题采集资料、对比来源、生成候选 Wiki 页面。
```

### 4.6 落地边界与非目标

这份方案定义终局，但实现时必须避免把“终局概念”误读成“下一轮全做”。

当前阶段不做：

1. 不立刻实现完整 GraphRAG。
2. 不立刻批量迁移全部 `cards/` 到 `wiki/`。
3. 不允许 Research 模式直接写 approved。
4. 不把课程目录、博客合集或 awesome list 当作技术结论。
5. 不让知识库替代当前仓库代码阅读和测试验证。
6. 不把 `D:\Develop\Knowledge\AI-KB` 当成代码工作区批量重构。

当前阶段优先做：

1. 保留现有 `cards/` schema 和检索链路。
2. 在新 Wiki 页面上试点 `llm-wiki-page-v1`。
3. 增加 validate / lint，不先重写 ingest 和 search 主链。
4. 让 `research` 先产出 candidate 和 source_index。
5. 用评估集验证页面类型权重是否真的提升检索质量。

共存原则：

```text
cards 是现有稳定资产。
wiki pages 是下一阶段增强资产。
search_kb 必须同时能搜 cards 和 wiki。
新增 schema 不能破坏现有 cards validate。
```

## 5. Wiki 页面类型

### 5.1 architecture

用于描述系统结构和长期架构。

示例：

1. `llm-wiki-knowledge-os.md`
2. `agent-memory-architecture.md`
3. `rag-runtime-architecture.md`

必须包含：

1. 目标。
2. 分层。
3. 边界。
4. 运行流程。
5. 验收方式。

### 5.2 decision

用于记录为什么选 A 不选 B。

必须包含：

1. 背景。
2. 备选方案。
3. 决策。
4. 代价。
5. 反悔条件。
6. supersession 关系。

### 5.3 practice

用于沉淀可复用做法。

必须包含：

1. 适用场景。
2. 推荐做法。
3. 关键步骤。
4. 验证方式。
5. 常见错误。

### 5.4 pitfall

用于沉淀踩坑记录和避免重复失败。

必须包含：

1. 触发场景。
2. 错误表现。
3. 根因。
4. 下次直接采用的解决方式。
5. 不要重复尝试的路径。

### 5.5 comparison

用于对比技术路线。

示例：

1. `LLM Wiki vs RAG vs GraphRAG`
2. `File Search vs 自建向量库`
3. `LangGraph memory vs 自研 memory`

必须包含：

1. 对比维度。
2. 适用场景。
3. 不适用场景。
4. 当前项目推荐选择。

### 5.6 runbook

用于记录运行、维护、排障流程。

必须包含：

1. 前置条件。
2. 命令。
3. 正常输出。
4. 常见失败。
5. 回滚或降级。

### 5.7 term

用于术语、别名和中英文映射。

必须包含：

1. 标准术语。
2. 中文别名。
3. 英文别名。
4. 不推荐叫法。
5. 检索扩展词。

### 5.8 research

用于候选研究结论。

必须包含：

1. 研究问题。
2. 来源列表。
3. 当前结论。
4. 不确定点。
5. 下一步验证。

### 5.9 source_index

用于保存资料源索引，不直接当技术结论。

适合收录：

1. 课程目录。
2. 博客合集。
3. GitHub awesome list。
4. 工具列表。

TGLTommy.com 这类站点适合先作为 `source_index` 或 `research`，不能直接升级为 `approved practice`。

## 6. Ingest 八步流水线

正式 ingest 不只是抓网页，而是从 raw 到 candidate wiki 的编译过程。

```text
1. Discover
   根据主题、关键词、source policy 找到候选资料。

2. Fetch
   抓取 URL、README、release、论文摘要、博客正文或官方文档。

3. Normalize
   转成 Markdown / JSON，清理模板噪声，保留来源。

4. Classify
   判断 source_type、topic、page_type、可信度初值和风险标记。

5. Extract
   提取核心观点、实现模式、术语、代码片段、限制和反例。

6. Compile
   生成 candidate Wiki 页面或 candidate card。

7. Link
   写入 provenance、related_pages、contradicted_by、supersedes。

8. Index
   计算 SHA-256，更新 SQLite / FTS / vector / manifest。
```

增量策略：

1. 每个 raw source 保存 content hash。
2. hash 未变化时不重复编译。
3. 只重建 stale 页面相关索引。
4. embedding 失败时不阻断全文检索。
5. 单源失败不阻断整轮 daily / research。

## 7. Adaptive Query 路由

知识库查询不能所有问题都走同一套 top_k。

推荐 query 类型：

| 查询类型 | 路由策略 |
|---|---|
| 精确事实 | FTS / metadata 优先，读取 1-2 个 Wiki 页面 |
| 工程实践 | approved practice + pitfall 优先 |
| 架构设计 | architecture + decision + comparison |
| 新技术研究 | research + source_index + 官方最新资料 |
| 代码实现 | 当前项目代码 + approved card + 官方文档 |
| 踩坑排障 | pitfall + runbook + experience |
| 冲突判断 | contradicted_by + supersedes + source confidence |
| 学习路线 | source_index + term + comparison |

运行流程：

```text
用户任务
  -> Query Classifier
  -> 选择检索策略
  -> search_kb 返回摘要
  -> read_card 读取少量关键页面
  -> 组装 context package
  -> 当前项目代码验证
  -> 输出方案或执行代码
```

## 8. Save / 自动沉淀闭环

用户不应该每次提醒“沉淀一下”。智能体应当自己判断是否出现了可复用经验。

触发 Save 的场景：

1. 同一个 shell / 编码 / 测试问题反复出现。
2. 用户纠正了稳定偏好。
3. 某个失败有明确根因和可复用解决方式。
4. 新资料改变了未来选型。
5. 某次实现形成可复用模式。
6. 发现已有知识过期或冲突。

Save 不直接写入 approved：

```text
runtime observation
  -> candidate event
  -> candidate card / candidate wiki
  -> lint
  -> provenance check
  -> conflict check
  -> confidence gate
  -> approved
```

candidate 可以自动生成；approved 必须满足证据和治理条件。

## 9. Lint 治理

Lint 是防止知识库长胖、变脏、变错的核心。

检查项：

1. frontmatter 必填字段是否完整。
2. `status=approved` 是否有 provenance。
3. `confidence=high` 是否来自官方、项目验证或多源一致。
4. `freshness=volatile` 是否被当成稳定依据。
5. 是否出现真实凭据、API Key、密码或本地私有路径。
6. 是否存在提示注入短语。
7. 是否有 deprecated 页面仍被优先命中。
8. 是否有 contradict 但没有说明选择依据。
9. 是否有 candidate 被邮件或回答当成 approved。
10. 是否有纯课程目录被当成技术结论。

## 10. Research 模式

Research 模式用于主动扩展知识，而不是被动等待日报。

输入：

```text
research topic: "LLM Wiki vs RAG vs GraphRAG"
goal: "形成本地知识库下一阶段架构方案"
source_policy: official,paper,github,blog,course
```

输出：

1. raw source list。
2. source_index 页面。
3. research candidate 页面。
4. comparison 页面。
5. 需要二次确认的问题。
6. 可升级为 approved 的条件。

Research 模式必须区分：

1. 官方文档。
2. 论文。
3. 开源实现。
4. 博客观点。
5. 课程目录。
6. 我们自己的项目验证。

## 11. Confidence、Supersession 和 Contradiction

### 11.1 Confidence

推荐规则：

| confidence | 条件 |
|---|---|
| high | 当前项目已验证、官方文档、论文和项目实践一致 |
| medium | 可靠资料支持，但缺少当前项目验证 |
| low | 单一博客、课程目录、社区讨论或未复现经验 |

### 11.2 Supersession

当新页面替代既有页面时，不删除被替代页面，而是写明关系：

```yaml
supersedes:
  - cards/rag/vector-only-rag-superseded.md
superseded_by:
  - wiki/architecture/llm-wiki-knowledge-os.md
```

检索时：

1. 默认降低 superseded 页面权重。
2. 用户问演进原因时仍可读取。
3. 回答必须优先使用新页面。

### 11.3 Contradiction

当资料冲突时：

```yaml
contradicted_by:
  - wiki/research/long-context-replaces-vector-db.md
```

回答时必须说明：

1. 冲突是什么。
2. 当前选择哪个结论。
3. 选择依据是什么。
4. 哪些场景下另一个结论仍成立。

## 12. 幻觉回写风险

最大的风险不是模型答错，而是模型把错误答案写回知识库，之后又被自己检索出来当事实。

禁止路径：

```text
model answer -> approved wiki
```

允许路径：

```text
model answer
  -> candidate
  -> lint
  -> provenance
  -> conflict check
  -> verification
  -> approved
```

硬规则：

1. 没有 provenance，不得 approved。
2. 只有模型生成、没有来源，不得 high confidence。
3. 外部博客和课程目录不能单独支撑 approved practice。
4. 运行经验必须有命令、错误、修复或项目验证证据。
5. 涉及高变化 API，必须标记 `freshness: check-before-implementation` 或 `volatile`。

## 13. 运行控制面

知识库根目录应逐步补齐控制面文件。

```text
D:\Develop\Knowledge\AI-KB
  index.md
  log.md
  hot.md
  governance.md
  research.md
```

### 13.1 index.md

知识库总入口。

内容：

1. 主题目录。
2. approved 页面入口。
3. 最近更新。
4. 常用查询。
5. 页面类型说明。

### 13.2 log.md

记录重要知识变更。

内容：

1. 新增页面。
2. 升级 approved。
3. deprecated / superseded。
4. 重要冲突。
5. 重大 ingest 事件。

### 13.3 hot.md

记录近期高频和高价值主题。

内容：

1. 最近 7 天高频搜索。
2. 最近 7 天失败查询。
3. 值得研究的主题。
4. candidate 升级队列。

### 13.4 governance.md

记录治理规则。

内容：

1. confidence 规则。
2. approved 条件。
3. safety 规则。
4. supersession 规则。
5. lint 规则。

### 13.5 research.md

记录研究 backlog。

内容：

1. 待爬取主题。
2. 待验证观点。
3. 待对比技术。
4. 待升级 source_index。

## 14. 需要爬取的知识关键词

关键词不是一次性写死，而是 Research / Daily 的种子。采集时应同时使用英文、中文、框架名、论文名、工具名和反模式词。

### 14.1 LLM Wiki / 知识操作系统

```text
LLM Wiki
AI knowledge base
knowledge operating system
knowledge OS for AI agents
private knowledge base for coding agents
AI coding private knowledge engineering
personal knowledge management for LLM
Markdown knowledge base MCP
LLM memory wiki
agent knowledge lifecycle
knowledge provenance LLM
知识操作系统
私域知识库
AI 编程私域知识
知识生命周期治理
```

### 14.2 RAG 未来形态

```text
future of RAG
RAG is not enough
long context vs RAG
retrieval augmented generation long context
attention as retrieval
soft retrieval LLM
RAG with long context models
RAG architecture 2025
RAG evaluation production
RAG failure modes
RAG provenance citation
RAG 的未来
长上下文 RAG
向量数据库 未来
显式向量库 下沉
上下文工程 RAG
```

### 14.3 GraphRAG

```text
GraphRAG
Microsoft GraphRAG
From Local to Global GraphRAG
graph retrieval augmented generation
knowledge graph RAG
entity relationship extraction LLM
community summary GraphRAG
global questions RAG
GraphRAG implementation
GraphRAG evaluation
图谱 RAG
知识图谱 RAG
全局问题 检索增强生成
```

### 14.4 Adaptive RAG / Self-RAG / Corrective RAG

```text
Adaptive RAG
Adaptive-RAG question complexity
Self-RAG
Corrective RAG
CRAG retrieval augmented generation
query routing RAG
RAG query classifier
RAG router
agentic RAG
multi-hop RAG
iterative retrieval RAG
RAG reflection
RAG verification
自适应 RAG
查询路由 RAG
反思式 RAG
纠错 RAG
```

### 14.5 Context Engineering

```text
context engineering
context engineering for agents
context packing
context budget
LLM context management
long context engineering
tool results in context
memory context injection
conversation summary memory
context pollution LLM
上下文工程
上下文打包
上下文预算
上下文污染
工具结果注入
```

### 14.6 Memory / 长短期记忆

```text
LLM memory architecture
agent memory architecture
short-term memory long-term memory LLM
LangGraph memory
LangChain memory
semantic memory episodic memory procedural memory
conversation memory summarization
memory retrieval agent
agent self-improving memory
长期记忆 短期记忆
结构化摘要 记忆
智能体自我学习
```

### 14.7 Agent 驾驭工程 / AI 编码助手

```text
AI coding agent steering
Claude Code skills
Codex AGENTS.md
agent rules attention problem
coding agent playbook
progressive disclosure agent rules
AI agent self learning
AI coding knowledge base
agent operating experience
commander mode coding agent
AI 编码助手 驾驭
规则治理 playbook
渐进式加载
AI 写代码 没有人味
自然代码 风格
```

### 14.8 Tool Call / MCP / File Search

```text
OpenAI file search
OpenAI vector stores
OpenAI tools file_search
MCP resources tools
Model Context Protocol knowledge base
MCP RAG server
local RAG MCP
agent tool calling best practices
tool calling security
tool permission boundary
File Search vs RAG
工具调用 安全边界
MCP 本地知识库
```

### 14.9 RAG 检索技术

```text
hybrid search RAG
BM25 dense retrieval RRF
RAG reranking
BGE-M3 hybrid retrieval
qwen3-rerank
RAG chunking strategies
Markdown chunking RAG
parent document retriever
metadata filtering RAG
RAG citation generation
RAGAS
retrieval evaluation MRR hit rate
混合检索
RRF 融合
重排序 RAG
元数据过滤 RAG
检索评估
```

### 14.10 资料源索引

```text
TGLTommy RAG
TGLTommy LLM RAG
LangChain Chatchat RAG
Haystack RAG
LlamaIndex RAG
Dify RAG agent
RAG open source production
awesome RAG
awesome LLM apps
AI engineering blog RAG
LLM application architecture
```

TGLTommy.com 处理规则：

1. 先收为 `source_index` 或 `research`。
2. 用来补主题和学习路线。
3. 不直接把课程目录当作技术结论。
4. 具体技术点要继续找官方文档、论文、源码或项目验证。

## 15. 与现有 AI-KB 的关系

当前系统已经具备：

1. Markdown 主知识资产。
2. SQLite / FTS / vector 派生索引。
3. hybrid search、RRF、rerank。
4. MCP tools/resources。
5. 每日采集、邮件摘要、候选卡片自动沉淀。
6. `approved / candidate` 状态。
7. `confidence / freshness / source_type` 字段。
8. cards validate、eval run、安全扫描和 ops run record。

下一阶段不是推倒重来，而是在现有能力上升级：

```text
cards
  -> wiki pages

status/confidence
  -> full governance schema

daily build
  -> research mode

search/read
  -> query/save/lint/research runtime

candidate card
  -> candidate wiki with provenance and conflict check

eval
  -> retrieval + governance + write-back safety eval
```

## 16. 分阶段落地

### 16.1 第一阶段：方案与 Schema 落盘

目标：

1. 新增本方案。
2. 定义 Wiki page frontmatter。
3. 明确页面类型。
4. 把关键词加入采集配置候选。

验收：

1. 文档存在。
2. README 链接到文档。
3. 关键字段可被后续测试引用。

### 16.2 第二阶段：Wiki 页面校验器

目标：

1. 新增 `wiki validate`。
2. 检查 page_type、provenance、status、confidence、supersession、contradiction。
3. approved 页面必须有 provenance。
4. high confidence 必须有强来源或项目验证说明。

验收：

1. candidate 可以缺部分强证据，但要标出不确定点。
2. approved 缺 provenance 会失败。
3. deprecated 页面被检索时降权。

### 16.3 第三阶段：Research 模式

目标：

1. 新增 `research run --topic`。
2. 使用关键词种子采集资料。
3. 生成 source_index 和 research candidate。
4. 不直接 approved。

验收：

1. 对 `LLM Wiki vs RAG vs GraphRAG` 能生成候选研究页。
2. TGLTommy 只作为 source_index。
3. 官方 / 论文 / GitHub / 博客的 source_type 分层正确。

### 16.4 第四阶段：Lint 与写回安全

目标：

1. 新增 `wiki lint`。
2. 检查幻觉回写风险。
3. 检查 candidate 是否被当成 approved。
4. 检查 conflict / supersession 是否影响检索权重。

验收：

1. 模型生成但无来源的页面不能 approved。
2. 有 `contradicted_by` 的页面回答时必须提示冲突。
3. 自动沉淀只写 candidate。

### 16.5 第五阶段：Adaptive Query

目标：

1. search_kb 增加 query_type 或自动 query classification。
2. 不同 query_type 使用不同页面类型权重。
3. Commander 调用知识库时能拿到更适合当前任务的 context package。

验收：

1. 架构问题优先命中 architecture / decision。
2. 踩坑问题优先命中 pitfall / runbook。
3. 新技术问题返回 research / source_index，但明确不是强依据。

## 17. 验收标准

最终成熟标准：

1. 能区分 RAG、GraphRAG 和 LLM Wiki 的使用场景。
2. 能把课程目录、博客观点、官方资料、项目验证分层处理。
3. 能自动发现值得沉淀的经验，但不会自动批准无来源结论。
4. 能按 query 类型选择 Wiki、RAG、GraphRAG、Research 或当前项目代码。
5. 能标记过期、冲突和被替代知识。
6. 能把关键词种子持续用于 daily / research 采集。
7. Commander / Codex 使用知识库时只注入少量高价值上下文，而不是把所有资料塞进上下文。

## 18. 当前决策

本项目下一阶段按以下口径推进：

```text
本地知识库的终局不是向量数据库，而是 LLM Wiki 知识操作系统。

Markdown / Wiki 是主知识资产。
Schema 管知识生命周期。
Index 负责可重建检索。
Runtime 提供 Query / Save / Lint / Research。
Commander 负责判断什么时候用知识库。
Codex 负责在任务中引用、验证和必要时生成 candidate。
approved 必须经过来源、冲突、可信度和安全检查。
```
