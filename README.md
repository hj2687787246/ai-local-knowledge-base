# ai-local-knowledge-base

更新时间：2026-04-30

本仓库用于开发本地工程知识库的工具代码，包括 MCP Server、索引器、采集器、检索逻辑、manifest 管理、评估脚本和命令行工具。

## 边界

```text
D:\Develop\Projects\ai-coding-commander
  只放：什么时候查知识库、怎么把检索结果纳入工作流。

D:\Develop\Projects\ai-local-knowledge-base
  放：MCP Server、索引器、采集器、检索逻辑、manifest、脚本。

D:\Develop\Knowledge\AI-KB
  放：Markdown 知识卡片、官方文档摘录、项目经验、日报、索引数据。
```

本仓库不直接沉淀长期知识内容；长期知识内容应写入 `D:\Develop\Knowledge\AI-KB`。

## 项目定位

本项目的知识边界是 **AI 应用开发工程知识库**，不是只服务 `RAG / Agent / MCP / LangChain / LangGraph` 的专题资料库。

凡是会影响 AI 应用开发的选型、实现、调试、上线和复盘的资料，都属于可沉淀范围：

- LLM API 接入、模型适配、流式输出、SSE、结构化输出、Function Calling / Tool Calling。
- Prompt Engineering：提示词结构、few-shot 正反例、structured output、prompt registry、提示词评估和反模式。
- Context Engineering：短期记忆、长期记忆、RAG context packing、工具结果注入、历史摘要、token budget 和上下文污染治理。
- AI Agent 驾驭工程：AI 编码助手协作、任务拆分、验证门禁、状态写回、复用来源说明和多窗口交接。
- RAG、Agent、MCP、工作流编排、Memory、多智能体、权限边界。
- LangChain、LangGraph、LlamaIndex、Dify、Haystack、FastAPI AI 服务等框架选型。
- 评估、LangSmith / tracing、日志、回放、成本、延迟、限流、重试和部署运维。
- 提示注入、敏感信息、外部资料可信度和工具越权防护。
- AI 聊天前端、引用展示、长任务状态、SSE / WebSocket 交互。
- 本地项目经验、踩坑记录、架构决策、面试表达和可复用工程模式。

`agent-rag` 只是历史第一批主题，不是长期目录上限。

## 目录

```text
src/ai_local_knowledge_base/
  mcp_server/   MCP 工具与 resources
  indexer/      Markdown 切块、全文索引、向量索引、manifest
  collectors/   GitHub、官方文档、arXiv、HN、网页、X 可选采集器
  retrieval/    search_kb、read_card、rerank、过滤和可信度处理
  storage/      文件、SQLite、manifest 读写
  evaluation/   检索质量评估

configs/        工具配置样例
scripts/        开发和运维脚本
tests/          单元测试和评估测试
docs/           方案、边界、实现记录
```

## 最终成熟系统边界

阶段只是内部施工节奏，不是交付终点。当前目标是完整本地工程知识库系统：

1. Markdown 是主知识资产。
2. SQLite/FTS、DashScope dense vector / 本地词项向量兜底和 rerank 是可重建派生层。
3. 检索结果携带 metadata filter、可信度、新鲜度、来源审计和安全标记。
4. MCP tools/resources 提供统一接口，写入能力必须确认。
5. GitHub、arXiv、HN、官方 RSS/Atom 采集器可配置、可限量、可失败降级。
6. 日报、sources JSON、热度排序、邮件摘要、候选卡片和人工确认流程形成闭环。
7. 评估集覆盖召回、MRR、来源完整、过期知识、敏感泄露和 must_not_include。

## 当前能力

本仓库按最终形态推进，阶段只作为内部施工节奏。

已具备的工程能力：

1. 从 `configs/default.yaml` 加载知识库、manifest、SQLite、向量索引和检索配置。
2. 从 Markdown 重建 manifest，并记录 `sha256`、`indexed_at`、`chunker_version`、`embedding_model`、`index_status`。
3. 默认排除 `.env`、真实凭据、密钥文件、构建产物、缓存目录和依赖目录。
4. 重建 SQLite/FTS 派生索引和向量派生索引；默认配置优先使用 DashScope `text-embedding-v4`，缺少 `DASHSCOPE_API_KEY` 时退回 `local-token-v1`。
5. `search_kb` 使用混合检索链路：本地同义词 query expansion、SQLite/FTS、SQLite 表内 CJK 兜底、向量召回、metadata filter、RRF 融合、轻量 rerank、Markdown 降级；metadata filter 在候选截断前执行，dense vector 查询失败时不会拖垮主检索链路。
6. 通过 CLI 或 MCP payload 执行 `search_kb`、`read_card`、`latest_daily`、`find_related_projects`、resources list 和权限查询；manifest 中的 resource URI 可被真实 MCP client 直接读取。
7. `configs/default.yaml` 支持 `collectors.collection_topics`，每日维护默认按 AI 应用开发多主题轮转采集，而不是只跑 `agent rag`。
8. 生成主题日报和 `sources-YYYY-MM-DD.json`，写入 `popularity_score`、`popularity_signals`、`final_score` 和 `failed_sources`。
9. 将日报来源升级为候选知识卡片，默认保留 `status: candidate`，CLI 和 MCP 写入工具都必须显式确认。
10. 验证知识卡片 schema：`schema_version`、`status`、`source_type`、`source_url/source`、`updated_at`、`confidence`、`freshness`、`applies_to`。
11. 审计知识新鲜度：高变化技术资料超过时限、`stale + approved`、`stale + high confidence` 会进入机器门禁。
12. 运行检索质量评估，覆盖 Top-K、MRR、来源完整率、敏感泄露、过期知识、must_not_include 和答案要点覆盖。
13. 对提示注入短语返回 `safety_flags`，并声明检索内容是资料文本。
14. 支持每日邮件摘要 dry-run/真实发送，SMTP 密码只从环境变量读取。
15. 支持每日维护脚本串联多主题采集、候选卡片沉淀、单封总览邮件、索引、卡片校验、新鲜度审计、评估、安全扫描和 ops run record。

## 常用命令

```powershell
$env:PYTHONPATH="src"
$env:DASHSCOPE_API_KEY="<填你的千问 API Key>"
$py = "C:\Users\26877\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe"

& $py -m ai_local_knowledge_base.cli index rebuild --config configs/default.yaml

& $py -m ai_local_knowledge_base.cli search `
  --knowledge-root "D:\Develop\Knowledge\AI-KB" `
  --query "dify rag agent" `
  --top-k 3

& $py -m ai_local_knowledge_base.cli search `
  --knowledge-root "D:\Develop\Knowledge\AI-KB" `
  --query "MCP resources" `
  --tag mcp `
  --min-confidence medium `
  --top-k 5

& $py -m ai_local_knowledge_base.cli latest-daily `
  --knowledge-root "D:\Develop\Knowledge\AI-KB" `
  --topic "agent rag" `
  --days 3

& $py -m ai_local_knowledge_base.cli daily build `
  --config configs/default.yaml `
  --knowledge-root "D:\Develop\Knowledge\AI-KB" `
  --topic "agent rag" `
  --date "2026-04-30"

& $py -m ai_local_knowledge_base.cli notify daily-email `
  --config configs/default.yaml `
  --sources-path "D:\Develop\Knowledge\AI-KB\daily\agent-rag\sources-2026-04-30.json" `
  --dry-run

& $py -m ai_local_knowledge_base.cli promote daily-to-cards `
  --knowledge-root "D:\Develop\Knowledge\AI-KB" `
  --topic "agent rag" `
  --sources-path "D:\Develop\Knowledge\AI-KB\daily\agent-rag\sources-2026-04-30.json"

& $py -m ai_local_knowledge_base.cli promote daily-to-cards `
  --knowledge-root "D:\Develop\Knowledge\AI-KB" `
  --topic "agent rag" `
  --sources-path "D:\Develop\Knowledge\AI-KB\daily\agent-rag\sources-2026-04-30.json" `
  --confirmed

& $py -m ai_local_knowledge_base.cli cards validate `
  --knowledge-root "D:\Develop\Knowledge\AI-KB"

& $py -m ai_local_knowledge_base.cli ops freshness-audit --config configs/default.yaml

& $py -m ai_local_knowledge_base.cli resources list `
  --knowledge-root "D:\Develop\Knowledge\AI-KB" `
  --limit 20

& $py -m ai_local_knowledge_base.cli mcp permissions

& $py -m ai_local_knowledge_base.cli eval run `
  --config configs/default.yaml `
  --eval-path eval/questions/kb-eval-seed.yaml `
  --report-path "D:\Develop\Knowledge\AI-KB\eval\reports\latest.json" `
  --top-k 5

.\scripts\daily-maintenance.ps1 `
  -Config configs/default.yaml `
  -KnowledgeRoot "D:\Develop\Knowledge\AI-KB" `
  -Date "2026-04-30"

& $py -m ai_local_knowledge_base.cli ops status --config configs/default.yaml

& $py -m ai_local_knowledge_base.cli ops health --config configs/default.yaml
```

## 运行闭环验证快照

2026-05-03 已补齐知识质量和过期知识门禁：

- 新增 `ops freshness-audit`，扫描 `cards/` 与 `wiki/` 的知识资产。
- 每日维护脚本在 `cards validate` 后执行新鲜度审计，结果写入 run record 的 `freshness_audit`。
- `ops health` 已把 `freshness_audit` 纳入健康门禁；存在阻断级过期、替代或冲突知识时会返回不健康。
- 审计会输出 `refresh_candidates`，把需要重新核对的高变化资料变成可执行刷新队列。
- 真实知识库审计：`checked_count: 654`、`high_change_count: 342`、`blocking_count: 0`、`warning_count: 0`、`refresh_candidate_count: 337`。
- 真实运行控制面：`ops health --config configs/default.yaml` 返回 `status: healthy`，其中 `freshness_audit: ok`。
- 代码验证：`Ran 109 tests ... OK`、`ruff check .` 通过、`compiled 36 files`。

## 成熟化验证快照

2026-04-30 已继续推进最终运行闭环并重新验证：

- 源码编译：`compiled 32 files`
- 全量测试：`Ran 82 tests ... OK`
- 真实 AI-KB 索引重建：`document_count: 59`，向量索引使用 `embedding_provider: dashscope`
- `dify rag agent` + `source_type=github` + `min_confidence=medium` 搜索：`candidate-langgenius-dify.md` 返回 `https://github.com/langgenius/dify`，并显示 `matched_by: hybrid_rerank`、`retrieval_channels: sqlite_fts, vector`、`index_status: fresh`
- MCP stdio resources：manifest 中 `kb://card/README.md` 可读，嵌套路径使用 `kb://card/cards%2Fresource.md` 编码后可读。
- MCP stdio search：`search_kb_tool` 支持 `tags/source_types/min_confidence` 等 metadata filter 参数。
- `daily build --config configs/default.yaml`：CLI 进入 collectors pipeline，支持配置 `official_rss`，单源失败会记录到 `failed_sources`。
- 真实 `daily build`：`item_count: 30`，sources JSON 包含 `popularity_score`、`popularity_signals`、`final_score` 和 `failed_sources`。
- 邮件真实发送：`status: sent`、`dry_run: false`、`recipient_count: 1`，SMTP 密码只从 `AI_KB_SMTP_PASSWORD` 读取；邮件正文会直接调用 Qwen / DashScope Chat 生成中文技术摘要，失败时退回规则摘要。多主题每日维护只发一封 `AI 应用开发` 总览邮件，避免每个主题单独发信。
- 自动沉淀：每日维护脚本会在采集后执行 `promote daily-to-cards --confirmed`，把来源自动写入 `D:\Develop\Knowledge\AI-KB\cards\agent-rag\`，默认状态 `candidate`。
- 每日维护脚本：`scripts/daily-maintenance.ps1` 写入 `D:\Develop\Knowledge\AI-KB\ops\runs\2026-04-30.json`，状态 `completed`。
- Windows 计划任务：`AI-KB-Daily-Maintenance` 已创建，状态 `Ready`，每天北京时间 10:00 运行。
- `enabled_sources: official` 会展开为配置的 `official_rss`，避免裸 `official` 造成无 collector 失败。
- `promote daily-to-cards`：无 `--confirmed` 返回 `status=blocked` 且不写文件，有 `--confirmed` 才写候选卡片。
- 临时移走 SQLite 索引后的搜索：返回 `matched_by: markdown_scan`、`index_status: missing`
- `latest-daily --days 3`：实际返回 1 篇日报，`count: 1`
- 中英文查询扩展：`知识库` 可自动扩展到 `RAG / 检索增强生成 / retrieval-augmented-generation / knowledge base` 并召回 RAG 相关资料；`agent / agentic / tool calling` 可自动扩展到 `智能体 / 工具调用 / ReAct` 并召回中文智能体资料；`知识库 --tag rag`、`文档问答` 与英文智能体反向扩展均已验证。
- 卡片 schema：`card_count: 53`、`invalid_count: 0`
- 评估集（`top_k=5`）：`question_count: 20`、`top_k_hit_rate: 1.0`、`mrr: 0.9166666666666666`、`source_completeness: 1.0`、`sensitive_leakage_count: 0`、`stale_knowledge_hit_count: 0`、`must_not_include_violation_count: 0`、`answer_point_coverage: 0.9692307692307692`
- 控制字符扫描：`finding_count: 0`
- Git 功能基线提交：`3174242 feat: establish local knowledge base system`

## 本地采集落盘位置

每日采集不会把资料写进代码仓，而是写入真实知识资产目录：

```text
D:\Develop\Knowledge\AI-KB\daily\agent-rag\2026-04-30.md
D:\Develop\Knowledge\AI-KB\daily\agent-rag\sources-2026-04-30.json
D:\Develop\Knowledge\AI-KB\daily\<topic-slug>\
D:\Develop\Knowledge\AI-KB\daily\ai-app-development\
D:\Develop\Knowledge\AI-KB\cards\<topic-slug>\
D:\Develop\Knowledge\AI-KB\index\
D:\Develop\Knowledge\AI-KB\ops\runs\
```

当前采集器主要保存来源元数据、评分、热度信号和 URL；完整网页正文未作为 raw snapshot 落盘。

## 向量模型

默认配置使用千问 / DashScope OpenAI compatible embeddings：

```yaml
index:
  embedding_provider: "dashscope"
  embedding_model: "text-embedding-v4"
  embedding_dimension: 1024
  embedding_api_base: "https://dashscope.aliyuncs.com/compatible-mode/v1"
  embedding_api_key_env: "DASHSCOPE_API_KEY"
  embedding_fallback_provider: "local-token-v1"
```

真实 API Key 只放在本机环境变量，不写入仓库：

```powershell
$env:DASHSCOPE_API_KEY="<填你的千问 API Key>"
```

如果定时任务需要长期使用，可写到用户级环境变量后重新打开终端：

```powershell
[Environment]::SetEnvironmentVariable("DASHSCOPE_API_KEY", "<填你的千问 API Key>", "User")
```

DashScope 单条 embedding 输入会在请求边界截断到 8192 字符，避免某篇长 Markdown 触发 400 后导致整轮向量索引降级。

## MCP

安装可选依赖后启动 stdio MCP Server：

```powershell
$env:PYTHONPATH="src"
$env:AI_KB_ROOT="D:\Develop\Knowledge\AI-KB"
$env:DASHSCOPE_API_KEY="<填你的千问 API Key>"
$py = "C:\Users\26877\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe"
& $py -m ai_local_knowledge_base.mcp_server.server
```

默认只读工具：

- `search_kb_tool(query, top_k=5, tags=[], source_types=[], statuses=[], freshness=[], min_confidence="", path_prefixes=[])`
- `read_card_tool(relative_path)`
- `latest_daily_tool(topic, days=7)`
- `find_related_projects_tool(topic, top_k=5)`
- `tool_permissions_tool()`

写入工具必须显式确认：

- `promote_daily_to_card_tool(sources_path, topic, confirmed=false)`

MCP resources：

- `kb://manifest`
- `kb://card/{relative_path}`

详细接入和运维见：

- `docs/codex-knowledge-workflow.md`
- `docs/operations.md`
- `docs/final-runtime-shape.md`
- `docs/llm-wiki-knowledge-os.md`
