# 本地工程知识库最终运行形态

更新时间：2026-04-30

## 1. 目标态

本项目最终不是一个单独常驻后台服务，而是一个本地工程知识中台：

```text
D:\Develop\Knowledge\AI-KB
  Markdown 主知识资产
  + manifest / SQLite FTS / vector 派生索引
  + MCP stdio 按需检索
  + Windows 定时维护任务
  + Codex / 指挥官编码前检索工作流
```

目标是让 Codex、指挥官和其他 AI 编码助手在写复杂代码前，能够稳定检索本地资料，并在输出时说明来源、采用点、调整点和未照搬原因。

## 2. 标准运行方式

### 2.1 MCP Server 按需启动

本地工具优先使用 MCP `stdio` 形态。AI 客户端需要工具时，把 MCP Server 当作子进程拉起，通过标准输入输出通信。

标准启动命令：

```powershell
Set-Location "D:\Develop\Projects\ai-local-knowledge-base"
$env:PYTHONPATH="src"
$env:AI_KB_ROOT="D:\Develop\Knowledge\AI-KB"
$env:DASHSCOPE_API_KEY="<填你的千问 API Key>"
$py = "C:\Users\26877\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe"
& $py -m ai_local_knowledge_base.mcp_server.server
```

推荐 MCP client 配置形态：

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

不建议一开始做 Streamable HTTP 或 daemon。只有出现跨机器、多用户或远程访问需求时，才升级为 HTTP 服务形态。

### 2.2 派生索引定时重建

Markdown 是主知识资产，manifest、SQLite/FTS 和 vector 都是可重建派生层。Markdown 发生变更后必须重建索引。

标准命令：

```powershell
Set-Location "D:\Develop\Projects\ai-local-knowledge-base"
$env:PYTHONPATH="src"
$env:DASHSCOPE_API_KEY="<填你的千问 API Key>"
$py = "C:\Users\26877\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe"
& $py -m ai_local_knowledge_base.cli index rebuild --config configs/default.yaml
```

默认向量后端为 DashScope `text-embedding-v4`，配置只保存 `embedding_api_key_env: DASHSCOPE_API_KEY`，真实 Key 不进入仓库。没有 Key 或调用失败时，系统按 `embedding_fallback_provider: local-token-v1` 退回本地词项向量；检索阶段 dense vector 不可用时，SQLite/FTS 仍然作为主通道返回结果。

### 2.3 采集和日报定时运行

采集用于补充候选资料，不直接替代长期知识卡片。单来源失败必须记录到 `failed_sources`，不能阻断整份日报。

标准命令：

```powershell
Set-Location "D:\Develop\Projects\ai-local-knowledge-base"
$env:PYTHONPATH="src"
$py = "C:\Users\26877\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe"
& $py -m ai_local_knowledge_base.cli daily build `
  --config configs/default.yaml `
  --knowledge-root "D:\Develop\Knowledge\AI-KB" `
  --topic "agent rag" `
  --date "<YYYY-MM-DD>"
```

### 2.4 候选卡片人工确认

日报来源升级为长期知识卡片时，必须显式确认。

不确认时只返回阻断结果，不写文件：

```powershell
& $py -m ai_local_knowledge_base.cli promote daily-to-cards `
  --knowledge-root "D:\Develop\Knowledge\AI-KB" `
  --topic "agent rag" `
  --sources-path "D:\Develop\Knowledge\AI-KB\daily\agent-rag\sources-<YYYY-MM-DD>.json"
```

确认后才允许写候选卡片：

```powershell
& $py -m ai_local_knowledge_base.cli promote daily-to-cards `
  --knowledge-root "D:\Develop\Knowledge\AI-KB" `
  --topic "agent rag" `
  --sources-path "D:\Develop\Knowledge\AI-KB\daily\agent-rag\sources-<YYYY-MM-DD>.json" `
  --confirmed
```

候选卡片默认 `status: candidate`，不能直接等同于已审核长期知识。

## 3. 推荐脚本

最终形态建议保留三个脚本入口，脚本只负责串联已有 CLI，不重新实现业务逻辑。

### 3.1 `scripts/start-mcp.ps1`

用途：手动启动 MCP Server，方便客户端接入前调试。

```powershell
Set-Location "D:\Develop\Projects\ai-local-knowledge-base"
$env:PYTHONPATH="src"
$env:AI_KB_ROOT="D:\Develop\Knowledge\AI-KB"
$env:DASHSCOPE_API_KEY="<填你的千问 API Key>"
$py = "C:\Users\26877\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe"
& $py -m ai_local_knowledge_base.mcp_server.server
```

### 3.2 `scripts/rebuild-index.ps1`

用途：重建 manifest、SQLite/FTS 和 vector 派生索引。

```powershell
Set-Location "D:\Develop\Projects\ai-local-knowledge-base"
$env:PYTHONPATH="src"
$py = "C:\Users\26877\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe"
& $py -m ai_local_knowledge_base.cli index rebuild --config configs/default.yaml
```

### 3.3 `scripts/daily-maintenance.ps1`

用途：定时维护入口，按顺序执行采集、索引、卡片校验、评估和安全扫描。

```powershell
Set-Location "D:\Develop\Projects\ai-local-knowledge-base"
$env:PYTHONPATH="src"
$py = "C:\Users\26877\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe"
$today = Get-Date -Format "yyyy-MM-dd"

& $py -m ai_local_knowledge_base.cli daily build `
  --config configs/default.yaml `
  --knowledge-root "D:\Develop\Knowledge\AI-KB" `
  --topic "agent rag" `
  --date $today

& $py -m ai_local_knowledge_base.cli index rebuild --config configs/default.yaml

& $py -m ai_local_knowledge_base.cli cards validate `
  --knowledge-root "D:\Develop\Knowledge\AI-KB"

& $py -m ai_local_knowledge_base.cli eval run `
  --config configs/default.yaml `
  --eval-path eval/questions/kb-eval-seed.yaml `
  --report-path "D:\Develop\Knowledge\AI-KB\eval\reports\latest.json" `
  --top-k 5

& $py scripts\scan_control_chars.py --knowledge-root "D:\Develop\Knowledge\AI-KB"
```

## 4. Windows 计划任务

定时任务只跑维护脚本，不负责常驻 MCP Server。

建议每天晚上运行：

```powershell
schtasks /Create `
  /TN "AI-KB-Daily-Maintenance" `
  /SC DAILY `
  /ST 23:30 `
  /TR "pwsh -ExecutionPolicy Bypass -File D:\Develop\Projects\ai-local-knowledge-base\scripts\daily-maintenance.ps1"
```

查看任务：

```powershell
schtasks /Query /TN "AI-KB-Daily-Maintenance" /V /FO LIST
```

删除任务：

```powershell
schtasks /Delete /TN "AI-KB-Daily-Maintenance" /F
```

## 5. 编码前检索工作流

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

## 6. 验收门禁

最终形态接入完成后，必须满足以下门禁：

1. MCP client 能看到只读工具：
   - `search_kb_tool`
   - `read_card_tool`
   - `latest_daily_tool`
   - `find_related_projects_tool`
   - `tool_permissions_tool`
2. `dify rag agent` 检索命中 `cards/agent-rag/candidate-langgenius-dify.md`。
3. metadata filter 真实生效，例如 `source_type=github`、`min_confidence=medium`、`top_k=1`。
4. `kb://manifest` 中的 `kb://card/...` resource URI 能被 MCP client 直接读取。
5. Windows 计划任务能成功触发维护脚本。
6. `cards validate` 输出 `invalid_count: 0`。
7. `eval run --top-k 5` 输出：
   - `top_k_hit_rate: 1.0`
   - `source_completeness: 1.0`
   - `sensitive_leakage_count: 0`
   - `must_not_include_violation_count: 0`
   - `answer_point_coverage: 1.0`
8. 控制字符扫描输出 `finding_count: 0`。

## 7. 后续增强边界

以下是增强项，不阻断当前最终形态接入：

1. 扩充真实 `source_type=official` 官方文档卡片。
2. 在现有 DashScope embedding 基础上继续接入外部 rerank 后端。
3. 增加更多主题的日报采集任务。
4. 接入更多 MCP client。
5. 将 MCP 从本地 `stdio` 升级为远程 HTTP 服务。

只有出现多机器、多用户、远程共享或 Web 控制台需求时，才考虑 HTTP 化和服务化。
