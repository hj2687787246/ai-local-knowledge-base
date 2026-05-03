# ai-local-knowledge-base 运维手册

更新时间：2026-04-30

## 1. 初始化

```powershell
Set-Location "D:\Develop\Projects\ai-local-knowledge-base"
$env:PYTHONPATH="src"
$py = "C:\Users\26877\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe"
git status --short --branch
```

知识资产目录固定为：

```text
D:\Develop\Knowledge\AI-KB
```

工具配置：

```text
configs/default.yaml
```

## 2. 索引

重建 manifest、SQLite/FTS 和向量索引：

```powershell
& $py -m ai_local_knowledge_base.cli index rebuild --config configs/default.yaml
```

预期输出包含：

```text
document_count
manifest_path
sqlite.sqlite_path
vector.vector_path
vector.embedding_provider
```

Markdown 修改后必须重建索引；如果索引缺失或过期，`search_kb` 会降级 Markdown 扫描并返回 `index_status`。

默认配置优先使用 DashScope `text-embedding-v4` 生成 dense vector。真实 API Key 只从环境变量读取，不写入配置文件：

```powershell
$env:DASHSCOPE_API_KEY="<填你的千问 API Key>"
```

如果没有设置 `DASHSCOPE_API_KEY`，索引重建会按 `embedding_fallback_provider: local-token-v1` 退回本地词项向量；如果检索阶段 dense vector 查询失败，系统仍返回 SQLite/FTS 结果，只是本次不会带 `vector` 召回通道。

## 3. 检索

基础检索：

```powershell
& $py -m ai_local_knowledge_base.cli search `
  --knowledge-root "D:\Develop\Knowledge\AI-KB" `
  --query "dify rag agent" `
  --top-k 3
```

带 metadata filter：

```powershell
& $py -m ai_local_knowledge_base.cli search `
  --knowledge-root "D:\Develop\Knowledge\AI-KB" `
  --query "MCP resources" `
  --tag mcp `
  --source-type official `
  --min-confidence medium `
  --top-k 5
```

结果应包含：

```text
source_url
source_path
source_type
confidence
freshness
matched_by
retrieval_channels
index_status
safety_flags
```

## 4. 采集

从已有 sources JSON 生成日报：

```powershell
& $py -m ai_local_knowledge_base.cli daily build `
  --config configs/default.yaml `
  --knowledge-root "D:\Develop\Knowledge\AI-KB" `
  --topic "agent rag" `
  --date "2026-04-30" `
  --sources-path "D:\Develop\Knowledge\AI-KB\daily\agent-rag\sources-2026-04-30.json"
```

直接从启用来源采集：

```powershell
& $py -m ai_local_knowledge_base.cli daily build `
  --config configs/default.yaml `
  --knowledge-root "D:\Develop\Knowledge\AI-KB" `
  --topic "agent rag" `
  --date "2026-04-30" `
  --sources github arxiv hn
```

采集策略在 `configs/default.yaml` 的 `collectors` 段维护：

```yaml
collectors:
  enabled_sources: github,arxiv,hn
  official_rss:
  collection_topics: ai application architecture,prompt engineering,context engineering,ai agent steering engineering,llm api structured output streaming,rag evaluation hybrid retrieval rerank,agent tool calling workflow memory,mcp server resources tools,langchain langgraph production,ai app observability evaluation langsmith,ai app deployment cost latency,prompt injection ai security,ai chat frontend sse websocket
  default_limit: 10
  timeout_seconds: 20
  rate_limit_seconds: 0
  continue_on_failure: true
```

`collection_topics` 是每日维护默认轮转主题。它把知识库范围从 `agent rag` 扩到 AI 应用开发工程域，包括模型接入、提示词工程、上下文工程、AI Agent 驾驭工程、流式输出、结构化输出、RAG、Agent、MCP、评估、可观测性、部署、成本、安全和前端体验。

如需加入官方文档 RSS/Atom，在配置中填写逗号分隔列表：

```yaml
collectors:
  official_rss: https://example.com/rss,https://docs.example.com/feed.xml
```

也可以在单次命令中显式传入，CLI 显式参数优先于配置：

```powershell
& $py -m ai_local_knowledge_base.cli daily build `
  --config configs/default.yaml `
  --knowledge-root "D:\Develop\Knowledge\AI-KB" `
  --topic "agent rag" `
  --date "2026-04-30" `
  --official-rss "https://example.com/rss"
```

单来源失败应进入 `failed_sources`，不阻断整份日报。

日报 sources JSON 会保留：

```text
popularity_score
popularity_signals
final_score
failed_sources
```

排序按相关性、热度、新鲜度和来源可信度的综合分执行。低热度资料不会被删除，只会降权展示，并在邮件摘要中提示编码前核对来源。

## 5. 邮件摘要

邮件摘要业务逻辑在 Python CLI 中，PowerShell 脚本只负责串联命令。真实 SMTP 密码只放在环境变量里，不写配置文件：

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

启用 `dashscope_chat` 后，邮件会直接调用 Qwen / DashScope Chat 把英文来源整理成中文技术摘要；Qwen 超时、缺少 `DASHSCOPE_API_KEY` 或调用失败时不阻断邮件，会退回规则摘要。

需要预览时仍可显式 dry-run：

```powershell
& $py -m ai_local_knowledge_base.cli notify daily-email `
  --config configs/default.yaml `
  --sources-path "D:\Develop\Knowledge\AI-KB\daily\agent-rag\sources-2026-04-30.json" `
  --dry-run `
  --preview-path "D:\Develop\Knowledge\AI-KB\daily\agent-rag\email-preview-2026-04-30.txt"
```

单独调试脚本：

```powershell
.\scripts\send-daily-email.ps1 `
  -Config configs/default.yaml `
  -SourcesPath "D:\Develop\Knowledge\AI-KB\daily\agent-rag\sources-2026-04-30.json" `
  -DryRun
```

真实发送前只在本机环境变量里放密码：

```powershell
$env:AI_KB_SMTP_PASSWORD="<填你的 SMTP 密码>"
```

缺少密码时非 dry-run 会返回 `status: blocked`，不会把密码写入配置、日志或预览文件。

## 6. 卡片升级

每日维护脚本会在 `daily build` 后自动执行候选卡片沉淀：

```text
D:\Develop\Knowledge\AI-KB\cards\agent-rag\
```

自动沉淀的卡片默认 `status: candidate`，属于知识库内容，但不是已审核高可信知识。人工命令仍保留确认门禁；不带 `--confirmed` 时命令只返回阻断结果，不写文件：

```powershell
& $py -m ai_local_knowledge_base.cli promote daily-to-cards `
  --knowledge-root "D:\Develop\Knowledge\AI-KB" `
  --topic "agent rag" `
  --sources-path "D:\Develop\Knowledge\AI-KB\daily\agent-rag\sources-2026-04-30.json"
```

人工或主控窗口确认后，再显式执行写入：

```powershell
& $py -m ai_local_knowledge_base.cli promote daily-to-cards `
  --knowledge-root "D:\Develop\Knowledge\AI-KB" `
  --topic "agent rag" `
  --sources-path "D:\Develop\Knowledge\AI-KB\daily\agent-rag\sources-2026-04-30.json" `
  --confirmed
```

候选卡片默认 `status: candidate`，不能直接等同于已审核长期知识。人工或主控窗口确认后，才可改为 `status: approved`。

验证卡片 schema：

```powershell
& $py -m ai_local_knowledge_base.cli cards validate `
  --knowledge-root "D:\Develop\Knowledge\AI-KB"
```

预期 `invalid_count: 0`。

## 7. 新鲜度审计

知识过期不是只靠 frontmatter 自觉维护。每日维护会执行新鲜度审计，把高变化技术资料的 `freshness`、`confidence`、`status` 和 `updated_at` 纳入机器门禁：

```powershell
& $py -m ai_local_knowledge_base.cli ops freshness-audit --config configs/default.yaml
```

审计范围覆盖：

```text
cards/
wiki/
schema_version: ai-local-kb-card-v1
schema_version: llm-wiki-page-v1
```

阻断规则：

```text
freshness=stale 且 status=approved
freshness=stale 且 confidence=high
高变化资料 freshness=current 超过 90 天且 status=approved
高变化资料 freshness=current 超过 90 天且 confidence=high
存在 contradicted_by 且 status=approved 或 confidence=high
存在 superseded_by 且仍保持 approved 或 current/stable high confidence
approved 资料的 supersedes/superseded_by/contradicted_by 本地引用无法解析
```

提醒规则：

```text
高变化资料 freshness=stable 超过 180 天
```

高变化资料包括 OpenAI、DashScope、Qwen、LangChain、LangGraph、MCP、Tool Calling、Structured Output、Streaming、SSE、WebSocket、LLM API、SDK 等容易快速变化的主题。稳定架构笔记不会因为时间久自动阻断，但会继续受 schema、来源和评估门禁约束。

预期正式运行输出：

```text
status: ok
blocking_count: 0
refresh_candidate_count
refresh_candidates
```

`refresh_candidates` 是自动刷新队列，不代表系统失败。它会列出 `check-before-implementation`、高变化 current 临近复核期、存在 supersession/contradiction 关系的资料，供后续采集、Research 或人工复核优先处理。

## 8. 评估

运行 20 条固定评估集：

```powershell
& $py -m ai_local_knowledge_base.cli eval run `
  --config configs/default.yaml `
  --eval-path eval/questions/kb-eval-seed.yaml `
  --report-path "D:\Develop\Knowledge\AI-KB\eval\reports\latest.json"
```

关键指标：

```text
question_count
top_k_hit_rate
mrr
source_completeness
sensitive_leakage_count
stale_knowledge_hit_count
must_not_include_violation_count
answer_point_coverage
```

## 9. 安全扫描

控制字符扫描：

```powershell
& $py scripts\scan_control_chars.py --knowledge-root "D:\Develop\Knowledge\AI-KB"
```

预期 `finding_count: 0`。

提示注入防护由检索和读取 payload 返回 `safety_flags`，发现常见短语时标记 `prompt_injection_phrase`。

## 10. 每日维护闭环

每日维护主入口：

```powershell
.\scripts\daily-maintenance.ps1 `
  -Config configs/default.yaml `
  -KnowledgeRoot "D:\Develop\Knowledge\AI-KB" `
  -Date "2026-04-30"
```

脚本顺序固定为：

```text
foreach topic in collection_topics:
  daily build
  promote daily-to-cards --confirmed
write digest sources JSON: daily/ai-app-development/sources-<date>.json
notify daily-email once for AI 应用开发
index rebuild
cards validate
ops freshness-audit
eval run --top-k 5
scan_control_chars.py
ops write-run-record
```

临时只跑一个主题时再显式传：

```powershell
.\scripts\daily-maintenance.ps1 `
  -Config configs/default.yaml `
  -KnowledgeRoot "D:\Develop\Knowledge\AI-KB" `
  -Topic "agent rag" `
  -Date "2026-04-30"
```

运行记录写入：

```text
D:\Develop\Knowledge\AI-KB\ops\runs\<date>.json
```

运行记录会保留：

```text
topics
topic_runs
digest_sources_path
failed_sources
steps
paths
freshness_audit
```

手动写入运行记录的 CLI：

```powershell
& $py -m ai_local_knowledge_base.cli ops write-run-record `
  --knowledge-root "D:\Develop\Knowledge\AI-KB" `
  --date "2026-04-30" `
  --payload-path ".\run-payload.json"
```

## 11. Windows 计划任务

创建任务：

```powershell
schtasks /Create `
  /TN "AI-KB-Daily-Maintenance" `
  /SC DAILY `
  /ST 10:00 `
  /TR "pwsh -ExecutionPolicy Bypass -File D:\Develop\Projects\ai-local-knowledge-base\scripts\daily-maintenance.ps1"
```

手动触发、查看、删除：

```powershell
schtasks /Run /TN "AI-KB-Daily-Maintenance"
schtasks /Query /TN "AI-KB-Daily-Maintenance" /V /FO LIST
schtasks /Delete /TN "AI-KB-Daily-Maintenance" /F
```

验收计划任务时，应检查当天 `ops\runs\<date>.json` 是否存在并包含每步状态。

## 12. 运行控制面

`ops status` 给人看，永远返回 0，适合日常巡检：

```powershell
& $py -m ai_local_knowledge_base.cli ops status --config configs/default.yaml
```

`ops health` 是机器门禁，不健康时返回 1：

```powershell
& $py -m ai_local_knowledge_base.cli ops health --config configs/default.yaml
```

健康门禁覆盖：

```text
knowledge_root exists
scheduled_task registered
latest_run recent and completed
collection_output item_count > 0
email_delivery sent
model_summary dashscope_chat
eval_quality meets thresholds
freshness_audit no blocking findings
freshness_audit refresh candidates visible
sqlite_schema current
manifest fresh
vector_index readable
cards validate
wiki validate and lint
```

默认质量阈值：

```text
question_count >= 20
top_k_hit_rate >= 0.90
mrr >= 0.80
source_completeness >= 1.0
answer_point_coverage >= 0.90
sensitive_leakage_count = 0
stale_knowledge_hit_count = 0
must_not_include_violation_count = 0
```

临时 dry-run 调试可显式放宽邮件门禁，但正式运行不要使用：

```powershell
& $py -m ai_local_knowledge_base.cli ops health `
  --config configs/default.yaml `
  --allow-email-dry-run
```

## 13. 恢复

新窗口恢复顺序：

1. `AGENTS.md`
2. `.codex/AGENT.md`
3. `.codex/docs/当前状态.md`
4. `.codex/docs/当前任务.md`
5. `README.md`
6. `docs/operations.md`
7. `docs/codex-knowledge-workflow.md`

恢复后先运行：

```powershell
git status --short --branch
& $py -m unittest discover -s tests -v
```

没有新鲜验证证据，不写最终完成结论。
