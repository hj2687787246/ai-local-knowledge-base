# 本地工程知识库最终运行形态

更新时间：2026-04-30

## 1. 结论

这个项目的最终形态不是“能搜索 Markdown 的 demo”，而是一个每天真实运行的本地工程知识中台：

```text
外部技术来源
  GitHub / 官方文档 / HN / arXiv / RSS
        |
        v
每日采集与热度排序
        |
        v
日报 + sources JSON + 邮件摘要
        |
        v
人工确认后升级候选知识卡片
        |
        v
Markdown 主知识资产
        |
        v
manifest / SQLite FTS / DashScope vector 派生索引
        |
        v
MCP stdio 检索
        |
        v
Codex / 指挥官 / 其他 AI 编码助手
```

成熟项目的判断标准不是“文档写了这个目标”，而是每天能自动跑、失败能看见、结果能复用、质量能评估、敏感信息不会泄露。

## 1.1 知识范围升级

最终知识库的定位是 **AI 应用开发工程知识库**，不是 `agent rag` 单主题资料库。`agent-rag` 只是历史第一批目录。

默认收录范围：

1. LLM API：OpenAI、Qwen、Anthropic、Gemini、模型适配、fallback、限流、重试。
2. LLM 应用能力：流式输出、SSE、WebSocket、结构化输出、Function Calling、Tool Calling。
3. Prompt Engineering：提示词结构、few-shot 正反例、structured output、prompt registry、提示词评估和反模式。
4. Context Engineering：短期记忆、长期记忆、RAG context packing、工具结果注入、历史摘要、token budget 和上下文污染治理。
5. AI Agent 驾驭工程：AI 编码助手协作、任务拆分、验证门禁、状态写回、复用来源说明和多窗口交接。
6. RAG：切块、索引、混合检索、RRF、rerank、引用、幻觉控制、评估。
7. Agent：ReAct、工作流 Agent、工具权限、Memory、多步骤任务、多智能体协作。
8. MCP：tools/resources、权限边界、stdio/HTTP、Codex 接入。
9. 架构选型：LangChain、LangGraph、LlamaIndex、Dify、Haystack、FastAPI AI 服务分层。
10. 工程化：日志、Tracing、LangSmith、离线评估、回放、成本、延迟、并发、部署。
11. 安全：提示注入、敏感信息、工具越权、外部资料可信度。
12. 前端体验：聊天 UI、引用展示、长任务反馈、SSE/WebSocket 状态。
13. 项目经验：本地项目踩坑、架构决策、面试表达和可复用代码模式。

建议知识资产目录按工程域展开：

```text
cards/
  llm-api/
  rag/
  agent/
  mcp/
  orchestration/
  frameworks/
  evaluation-observability/
  deployment-ops/
  security/
  frontend-ai-ux/
  project-patterns/
  interview-job/

daily/
  ai-application-architecture/
  llm-api-structured-output-streaming/
  rag-evaluation-hybrid-retrieval-rerank/
  agent-tool-calling-workflow-memory/
  mcp-server-resources-tools/
```

既有 `cards/agent-rag/` 不必立即搬迁，但新增采集和新增卡片不应继续全部堆到这个目录。

## 2. 三个目录边界

```text
D:\Develop\Projects\ai-coding-commander
  只放：什么时候查知识库、怎么把检索结果纳入 Codex / 指挥官工作流。

D:\Develop\Projects\ai-local-knowledge-base
  放：MCP Server、CLI、采集器、索引器、检索逻辑、评估、运维脚本。

D:\Develop\Knowledge\AI-KB
  放：Markdown 知识卡片、日报、sources JSON、索引数据、评估报告。
```

这三个目录不能混用。长期知识资产不放进工具代码仓，工具代码也不写进知识资产仓。

## 3. 当前已运行能力

下面这些能力已有代码、测试或真实命令验证：

1. Markdown 是主知识资产。
2. manifest、SQLite/FTS、vector 索引可从 Markdown 重建。
3. 检索链路包含本地同义词 query expansion、SQLite/FTS、SQLite CJK 兜底、DashScope dense vector 或 `local-token-v1` 兜底、metadata filter、RRF 融合和轻量 rerank。
4. metadata filter 已在候选截断前执行。
5. MCP tools/resources 可用，`kb://manifest` 中的 `kb://card/...` URI 可读。
6. CLI `daily build --config` 已进入统一 collectors pipeline。
7. `configs/default.yaml` 支持 `collectors.collection_topics`，默认按 AI 应用开发多主题轮转采集。
8. 日报和 `sources-YYYY-MM-DD.json` 可生成。
9. sources JSON 包含 `popularity_score`、`popularity_signals`、`final_score` 和 `failed_sources`。
10. 邮件摘要 CLI 支持 dry-run，SMTP 密码只从环境变量读取。
11. `scripts/daily-maintenance.ps1` 默认读取 `collection_topics`，逐主题执行采集和候选卡片沉淀，随后生成单封 `AI 应用开发` 总览邮件，再统一重建索引、新鲜度审计、评估并写入 ops run record。
12. 候选卡片升级需要显式确认。
13. 评估集覆盖 Top-K、MRR、来源完整、敏感泄露、过期知识和答案点覆盖。
14. DashScope embedding 默认使用 `text-embedding-v4`，Key 只从 `DASHSCOPE_API_KEY` 环境变量读取。
15. `ops freshness-audit` 已把高变化知识过期、supersession、contradiction 和 refresh candidates 纳入机器门禁，并接入 `ops health`。

## 4. 真实运行闭环部件

这些部件已经纳入工具仓，验收时按真实命令运行，不只看文档文本：

1. `scripts/daily-maintenance.ps1`
   - 串联采集、邮件摘要、索引重建、卡片校验、新鲜度审计、评估、安全扫描和 ops run record。
   - 脚本必须能被 Windows 计划任务直接调用。

2. 热度排序标准
   - `SourceItem` 已沉淀统一的 `popularity_score` 和 `popularity_signals`。
   - GitHub 看 stars、forks、recent update。
   - HN 看 points、comments。
   - 官方文档看 source_type、freshness、发布时间。
   - arXiv 看发布时间、标题相关性、主题匹配。
   - 低热度资料降权，不直接删除。

3. 邮件摘要
   - 每日采集完成后发到用户邮箱。
   - 邮件必须直接用 Qwen / DashScope Chat 生成中文技术摘要，再突出技术点、创新点、可借鉴实现、风险点和已自动沉淀的候选卡片。
   - 多主题维护时只发一封 `AI 应用开发` 总览邮件，不按主题拆成多封邮件。
   - 邮箱密码只从环境变量读取，不进入仓库。
   - dry-run 默认只生成预览，不要求真实 SMTP 密码。

4. 运行日志和失败记录
   - 每天维护结果写入 `D:\Develop\Knowledge\AI-KB\ops\runs\<date>.json`。
   - 单来源失败不能阻断整条流水线，但必须记录来源、错误、时间和是否影响验收。

5. Windows 计划任务
   - 定时运行维护脚本。
   - 需要有创建、查看、手动触发、删除命令。
   - 验收时必须跑一次真实触发，不只看脚本文本。

## 5. 每日维护闭环

### 5.1 采集

使用配置驱动，不在命令里硬编码采集策略：

```powershell
Set-Location "D:\Develop\Projects\ai-local-knowledge-base"
$env:PYTHONPATH="src"
$py = "C:\Users\26877\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe"
$today = Get-Date -Format "yyyy-MM-dd"

& $py -m ai_local_knowledge_base.cli daily build `
  --config configs/default.yaml `
  --knowledge-root "D:\Develop\Knowledge\AI-KB" `
  --topic "ai application architecture" `
  --date $today
```

输出必须包含：

```text
daily_path
sources_path
item_count
failed_sources
```

每日维护默认不再只跑 `agent rag`，而是读取配置中的多主题列表：

```yaml
collectors:
  collection_topics: ai application architecture,prompt engineering,context engineering,ai agent steering engineering,coding agent knowledge feedback loop,llm api structured output streaming,rag evaluation hybrid retrieval rerank,agent tool calling workflow memory,mcp server resources tools,langchain langgraph production,ai app observability evaluation langsmith,ai app deployment cost latency,prompt injection ai security,ai chat frontend sse websocket
```

`scripts/daily-maintenance.ps1` 不传 `-Topic` 时按这批主题运行；临时只跑一个主题时再显式传 `-Topic "agent rag"`。脚本会为每个主题生成独立日报和候选卡片，但邮件阶段会合并为 `daily/ai-app-development/sources-<date>.json`，只发送一封总览邮件。

### 5.2 热度排序

成熟项目里不能只按抓取顺序展示资料。最终排序应由三类分数组合：

```text
final_score =
  relevance_score * 0.45
  + popularity_score * 0.35
  + freshness_score * 0.15
  + source_trust_score * 0.05
```

来源侧信号建议：

```text
GitHub:
  stars, forks, pushed_at, updated_at, topic relevance

HN:
  points, comments, published_at, title relevance

official:
  source_type=official, published_at, updated_at, freshness

arXiv:
  published_at, title relevance, abstract relevance
```

低热度资料不直接丢弃，因为冷门资料可能是官方更新、bug fix 或小而关键的实现。做法是降权展示，并在邮件里标记为“低热度但可关注”。

### 5.3 日报

日报是候选素材，不是长期知识卡片。它的职责是让用户快速看到今天收集了什么。

日报路径：

```text
D:\Develop\Knowledge\AI-KB\daily\<topic>\<YYYY-MM-DD>.md
D:\Develop\Knowledge\AI-KB\daily\<topic>\sources-<YYYY-MM-DD>.json
```

日报必须包含：

1. 今日来源总数。
2. 高价值资料列表。
3. 每条资料的来源、评分、发布时间、标签和摘要。
4. 单来源失败记录。
5. 明确声明日报只是候选素材。

### 5.4 邮件摘要

邮件摘要是成熟运行形态的核心，因为用户不应该每天打开目录翻 JSON。

邮件标题：

```text
[AI-KB] <topic> 技术日报 2026-04-30
```

多主题每日维护使用：

```text
[AI-KB] AI 应用开发 技术日报 2026-04-30
```

邮件正文标准结构：

```text
1. 今日结论
   今天最值得看的 3-5 条资料，以及为什么值得看。

2. 技术点
   新出现或值得复习的工程技术点。

3. 创新点
   和普通实现不同的设计、架构或产品思路。

4. 可借鉴实现
   可以迁移到本地项目的代码结构、接口设计、评估方法或运维方法。

5. 风险和不成熟点
   过期风险、缺少官方依据、只适合参考的候选资料。

6. 已自动沉淀为候选知识卡片
   给出已写入的候选卡片路径、来源和状态。

7. 失败来源
   哪些采集源失败，失败是否影响今天结果。
```

邮件发送必须满足：

1. SMTP 密码只从环境变量读取。
2. 支持 dry-run，只生成邮件预览不发送。
3. 发送失败必须记录，但不能破坏已经生成的日报和 sources JSON。
4. 邮件内容必须带来源 URL，不能只给模型总结。
5. 多主题维护只能发一封总览邮件，避免邮件过载。

建议配置形态：

```yaml
notifications:
  email_enabled: true
  smtp_host: "smtp.qq.com"
  smtp_port: 587
  smtp_username: "1814518742@qq.com"
  smtp_password_env: "AI_KB_SMTP_PASSWORD"
  email_from: "1814518742@qq.com"
  email_to: "1814518742@qq.com"
  use_tls: true
  dry_run: false
  summarizer_enabled: true
  summarizer_provider: "dashscope_chat"
  summarizer_timeout_seconds: 180
  summarizer_top_k: 5
  summarizer_model: "qwen-turbo"
  summarizer_api_base: "https://dashscope.aliyuncs.com/compatible-mode/v1"
  summarizer_api_key_env: "DASHSCOPE_API_KEY"
```

### 5.5 候选卡片升级

日报会自动沉淀为候选知识卡片，但不能自动变成已审核长期知识。每日维护脚本使用确认过的固定流程执行：

```powershell
& $py -m ai_local_knowledge_base.cli promote daily-to-cards `
  --knowledge-root "D:\Develop\Knowledge\AI-KB" `
  --topic "<topic>" `
  --sources-path "D:\Develop\Knowledge\AI-KB\daily\<topic-slug>\sources-$today.json" `
  --confirmed
```

自动沉淀后默认：

```text
status: candidate
freshness: check-before-implementation
confidence: medium 或 low
```

只有人工复核后才能改为：

```text
status: approved
```

### 5.6 索引重建

知识卡片或日报生成后重建派生索引：

```powershell
$env:DASHSCOPE_API_KEY="<填你的千问 API Key>"

& $py -m ai_local_knowledge_base.cli index rebuild --config configs/default.yaml
```

DashScope 不可用时不能让整套系统停摆。规则是：

```text
有 DASHSCOPE_API_KEY:
  使用 DashScope text-embedding-v4 生成 dense vector。

没有 DASHSCOPE_API_KEY 或调用失败:
  退回 local-token-v1。

检索时 dense vector 查询失败:
  保留 SQLite/FTS 结果，只是不带 vector 通道。
```

### 5.7 评估和安全扫描

每天维护后跑评估：

```powershell
& $py -m ai_local_knowledge_base.cli eval run `
  --config configs/default.yaml `
  --eval-path eval/questions/kb-eval-seed.yaml `
  --report-path "D:\Develop\Knowledge\AI-KB\eval\reports\latest.json" `
  --top-k 5
```

再跑控制字符扫描：

```powershell
& $py scripts\scan_control_chars.py --knowledge-root "D:\Develop\Knowledge\AI-KB"
```

关键指标不得退化：

```text
top_k_hit_rate >= 0.95
source_completeness = 1.0
sensitive_leakage_count = 0
must_not_include_violation_count = 0
answer_point_coverage >= 0.9
control_char finding_count = 0
```

## 6. MCP 按需检索

本地优先使用 MCP `stdio`。AI 客户端需要工具时，把 MCP Server 当作子进程拉起。

启动命令：

```powershell
Set-Location "D:\Develop\Projects\ai-local-knowledge-base"
$env:PYTHONPATH="src"
$env:AI_KB_ROOT="D:\Develop\Knowledge\AI-KB"
$env:DASHSCOPE_API_KEY="<填你的千问 API Key>"
$py = "C:\Users\26877\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe"
& $py -m ai_local_knowledge_base.mcp_server.server
```

推荐 MCP client 配置：

```json
{
  "mcpServers": {
    "ai-local-kb": {
      "command": "C:\\Users\\26877\\.cache\\codex-runtimes\\codex-primary-runtime\\dependencies\\python\\python.exe",
      "args": ["-m", "ai_local_knowledge_base.mcp_server.server"],
      "cwd": "D:\\Develop\\Projects\\ai-local-knowledge-base",
      "env": {
        "PYTHONPATH": "src",
        "AI_KB_ROOT": "D:\\Develop\\Knowledge\\AI-KB",
        "DASHSCOPE_API_KEY": "<填你的千问 API Key>"
      }
    }
  }
}
```

不建议当前阶段做常驻 daemon 或 HTTP 服务。只有出现跨机器、多用户、远程访问或 Web 控制台需求时，才升级为 Streamable HTTP。

## 7. Codex 编码前检索工作流

Codex 或指挥官遇到以下任务时必须先查本地知识库：

1. 新增复杂功能、架构设计、重构。
2. 使用 MCP、RAG、Agent、LangChain、LangGraph、OpenAI API、向量库等高变化技术。
3. 用户要求参考历史实现、官方文档、开源方案或避免重复造轮子。
4. 需要解释为什么采用某个工程方案。

标准检索命令：

```powershell
& $py -m ai_local_knowledge_base.cli search `
  --knowledge-root "D:\Develop\Knowledge\AI-KB" `
  --query "<当前任务关键词>" `
  --top-k 5 `
  --min-confidence medium
```

使用资料时必须说明：

```text
本次参考资料：

1. 来源：<本地路径或 source_url>
   采用：<采用的设计或约束>
   调整：<结合当前项目做的变化>
   未照搬：<没有直接复制的原因>
```

这个要求是系统约束，不是写总结时的礼貌话。目的是让用户知道 Codex 复用了什么资料、有没有瞎套、有没有使用过期知识。

## 8. 运行脚本最终形态

最终保留四个脚本入口：

```text
scripts/start-mcp.ps1
  手动启动 MCP Server。

scripts/rebuild-index.ps1
  重建 manifest、SQLite/FTS、vector 派生索引。

scripts/daily-maintenance.ps1
  每日维护主入口，给 Windows 计划任务调用。

scripts/send-daily-email.ps1
  单独调试邮件发送，支持 dry-run。
```

脚本只负责串联 CLI，不重新实现业务逻辑。所有业务逻辑必须在 Python 模块和 CLI 里。

`daily-maintenance.ps1` 标准顺序：

```text
1. 按 collection_topics 循环 daily build。
2. 每个主题执行 promote daily-to-cards --confirmed。
3. 汇总所有主题 sources JSON，写入 `daily/ai-app-development/sources-<date>.json`。
4. 发送一封 `AI 应用开发` daily email summary。
5. 全部主题结束后统一 index rebuild。
6. cards validate。
7. ops freshness-audit。
8. eval run --top-k 5。
9. scan_control_chars。
10. write ops run record，并记录 topics、topic_runs 和 freshness_audit。
```

## 8.1 额外治理问题

范围升级后，还要防止知识库从“小而窄”变成“大而乱”：

1. 主题漂移：采集主题必须有固定分类，不允许所有内容都落到 `agent-rag`。
2. 噪声膨胀：自动沉淀只能写 `status: candidate`，低热度和低可信资料不能自动升为 `approved`。
3. 重复资料：同一 URL、同一 GitHub repo、同一论文需要跨主题去重。
4. 中文检索桥接：中文问题要通过 query expansion 映射到英文工程术语，例如“流式输出 -> SSE / streaming response”，“可观测性 -> tracing / observability”。
5. 高变化 API：Qwen、OpenAI、LangChain、LangGraph、MCP 等资料必须带 freshness；超过 current 时限、`stale + approved`、`stale + high confidence`、已被替代但仍 approved、已被冲突证据推翻但仍 high confidence，都会进入机器门禁，编码前仍要二次确认官方最新文档。
6. 评估覆盖：评估集不能只测 RAG/Agent，要覆盖模型接入、SSE、结构化输出、部署、成本、安全、前端体验。
7. 邮件过载：多主题后邮件必须合并成一封总览摘要，不能每个主题发一封，也不能把所有来源原样堆给用户。

## 9. Windows 计划任务

定时任务只跑维护脚本，不负责常驻 MCP Server。

创建任务：

```powershell
schtasks /Create `
  /TN "AI-KB-Daily-Maintenance" `
  /SC DAILY `
  /ST 10:00 `
  /TR "pwsh -ExecutionPolicy Bypass -File D:\Develop\Projects\ai-local-knowledge-base\scripts\daily-maintenance.ps1"
```

手动触发：

```powershell
schtasks /Run /TN "AI-KB-Daily-Maintenance"
```

查看任务：

```powershell
schtasks /Query /TN "AI-KB-Daily-Maintenance" /V /FO LIST
```

删除任务：

```powershell
schtasks /Delete /TN "AI-KB-Daily-Maintenance" /F
```

验收时必须手动触发一次并检查运行记录，不能只看任务是否存在。

## 10. 失败处理

成熟项目必须把失败分级：

```text
P0:
  敏感信息泄露、路径逃逸、写入工具绕过确认。
  处理：立即停止维护任务，修复后重新验收。

P1:
  检索主链路不可用、metadata filter 假阴性、MCP resource 不可读。
  处理：阻断封版。

P2:
  单来源采集失败、邮件发送失败、某个 RSS 源不可用。
  处理：记录失败，不阻断日报和索引，但需要在邮件或运行记录里展示。

P3:
  低价值来源较多、摘要质量一般、标签不够细。
  处理：进入后续优化。
```

## 11. 最终验收门禁

最终运行形态验收必须同时满足代码门禁和运行门禁。

### 11.1 代码门禁

```powershell
$env:PYTHONPATH="src"
$py = "C:\Users\26877\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe"

& $py -c "import pathlib; files=list(pathlib.Path('src').rglob('*.py')); [compile(p.read_text(encoding='utf-8'), str(p), 'exec') for p in files]; print(f'compiled {len(files)} files')"
& $py -m unittest discover -s tests -v
```

要求：

```text
compiled <N> files
tests OK
```

### 11.2 检索门禁

```powershell
& $py -m ai_local_knowledge_base.cli search `
  --knowledge-root "D:\Develop\Knowledge\AI-KB" `
  --query "dify rag agent" `
  --top-k 1 `
  --source-type github `
  --min-confidence medium
```

要求：

```text
relative_path: cards/agent-rag/candidate-langgenius-dify.md
source_url: https://github.com/langgenius/dify
matched_by: hybrid_rerank
retrieval_channels 包含 sqlite_fts
index_status: fresh
```

### 11.3 MCP 门禁

要求：

```text
MCP client 能 list tools。
MCP client 能 read kb://manifest。
manifest 中的 kb://card/... URI 能直接 read_resource。
search_kb_tool 支持 metadata filter。
写入型工具 confirmed=false 时必须 blocked。
```

### 11.4 每日维护门禁

要求：

```text
daily report 已生成。
sources JSON 已生成。
邮件 dry-run 或真实发送成功。
failed_sources 已记录。
index rebuild 成功。
cards validate invalid_count=0。
freshness_audit blocking_count=0。
freshness_audit refresh_candidate_count 可见。
eval run 指标不退化。
control_char finding_count=0。
ops run record 已写入。
```

### 11.5 Windows 计划任务门禁

要求：

```text
schtasks /Query 能看到 AI-KB-Daily-Maintenance。
schtasks /Run 能手动触发。
触发后当天 ops run record 有记录。
失败时能看到失败来源和错误原因。
```

## 12. 后续增强边界

这些是增强项，不阻断最终运行闭环：

1. 接入外部 rerank 模型。
2. 增加更多主题的日报采集任务。
3. 接入更多 MCP client。
4. 将 MCP 从本地 `stdio` 升级为远程 HTTP 服务。
5. 做 Web 控制台查看日报和运行状态。

只有当系统已经能每天稳定运行后，才考虑这些增强。否则优先补运行闭环，不追求表面功能复杂。
