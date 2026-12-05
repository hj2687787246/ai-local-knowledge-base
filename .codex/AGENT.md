# ai-local-knowledge-base Codex 工作区

更新时间：2026-04-30

## 0. 规则分层

- 真正跨项目通用的规则统一看：`C:\Users\26877\.codex\AGENTS.md`
- 当前仓库入口、边界和敏感文件统一看：仓库根 `AGENTS.md`
- 当前文件只负责：**本地工程知识库项目自己的工作手册、恢复协议、验证规范和工程边界**

## 1. 当前定位

这个仓库的目标是交付本地工程知识库的最终形态：

```text
Markdown 主知识资产
  + SQLite / 全文索引 / manifest 派生层
  + 只读优先的 MCP 检索接口
  + 主题采集和来源归档
  + 日报到知识卡片升级流程
  + 编码前检索工作流
  + 多 Agent 共用同一知识库
```

内部可以按 V1、V2、V3、V4、V5 分段施工，但这些阶段只是执行节奏，不是用户要的终点。恢复、计划和验收必须始终指向最终形态结果。

## 2. 先读什么

新窗口优先读：

1. `.codex/docs/恢复入口.md`
2. `.codex/docs/当前状态.md`
3. `.codex/docs/当前任务.md`
4. `.codex/docs/协作偏好.md`
5. `.codex/docs/规则分层审计.md`
6. `.codex/docs/验收记录.md`
7. `README.md`
8. `docs/workspace-boundary.md`
9. `docs/ai-local-knowledge-base-final-plan.md`
10. `docs/llm-wiki-knowledge-os.md`
11. `configs/default.yaml`

如果用户问“当前做什么 / 继续 / 恢复”，只回答：

1. 最终目标。
2. 当前内部施工点。
3. 最近一次验证结果。
4. 下一步最小安全动作。
5. 是否有阻塞。

### 文档分工

- 事实：`.codex/docs/当前状态.md`、`.codex/docs/验收记录.md`
- 当前任务：`.codex/docs/当前任务.md`
- 偏好：`.codex/docs/协作偏好.md`
- 恢复路由：`.codex/docs/恢复入口.md`
- 规则治理：`.codex/docs/规则分层审计.md`
- 总执行文档：`docs/ai-local-knowledge-base-final-plan.md`

不要把事实、偏好、计划混写成同一种记忆。

## 3. 当前主线

当前主线是按最终形态执行，但内部从最小可验证闭环开始推进：

1. 先补项目工程骨架、测试入口和配置加载。
2. 实现 Markdown 扫描、敏感文件排除、manifest stale 检测。
3. 实现只读 `search_kb` / `read_card`，返回路径、摘要、来源、更新时间、可信度。
4. 接 MCP Server，把只读检索暴露给 AI 编码助手。
5. 增加检索质量评估集和验收脚本。
6. 再推进采集器、日报、卡片升级和多 Agent 共用能力。

这些是施工顺序，不是范围降级。

## 4. 非目标

- 不把本地知识库做进 `D:\Develop\Projects\Agent` 业务项目。
- 不重写 `D:\Develop\Projects\ai-coding-commander`。
- 不把长期知识内容沉淀在本工具代码仓。
- 不默认开放写入、删除、批量抓取、批量重建索引工具。
- 不一开始抓全网全量数据。
- 不让日报直接替代长期知识卡片。

## 5. 上下文预算

- 不回放长聊天。
- 不为保险起见重复灌大文档。
- 开始工作前先读取当前仓库真实规则、README、执行文档、涉及代码和测试入口。
- 涉及新框架、SDK、Agent、RAG、MCP、检索架构或高变化 API 时，先查本地知识库；本地不足时查官方最新文档或可靠最新来源。
- 使用知识库、官方文档、历史项目或开源实现时，最终说明来源、采用点、调整点和未照搬原因。

## 6. 工程原则

- Markdown 是主知识资产，SQLite、全文索引和 manifest 都是可重建的派生层。
- 当前检索主路径是 query expansion + SQLite/FTS + metadata filter + rerank；不把向量检索作为当前验收路径。
- 默认只读工具可以自动调用；写入、删除、批量采集、批量重建索引必须用户确认。
- 安全排除规则是核心能力，不是后续优化项。
- 复用成熟库和官方推荐路径，不为了显得复杂而自研框架或中转层。
- 规则、filter、metadata schema 只定义一次，避免业务层和检索层各拼一套表达。

## 7. 常用验证

本机 `python` 入口可能不可用时，优先使用 Codex bundled Python：

```powershell
$py = "C:\Users\26877\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe"
& $py -c "import pathlib; files=list(pathlib.Path('src').rglob('*.py')); [compile(p.read_text(encoding='utf-8'), str(p), 'exec') for p in files]; print(f'compiled {len(files)} files')"
```

通用 commander harness：

```powershell
$py = "C:\Users\26877\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe"
& $py "C:\Users\26877\.codex\skills\commander-mode\scripts\portable_harness.py" --cwd . status
```

后续补齐项目工程骨架后，优先增加：

```powershell
pytest
ruff check .
```

没有新鲜验证证据，不得声称“已完成 / 已通过 / 已收口”。

## 8. 写回规则

出现以下变化时，写回最窄真相源：

1. 当前任务、目标、范围或内部施工点变化。
2. 关键设计决策改变后续实现路径。
3. 阻塞出现或解除。
4. 可恢复子步骤完成。
5. 验证证据或验证失败更新。
6. 用户确认新的长期协作偏好。

默认写回 `.codex/docs/当前任务.md` 和 `.codex/docs/验收记录.md`，不要把聊天原文搬进文档。

## 9. 代码注释与日志规范

- 新增或重写源码文件时，文件头必须写清楚“当前文件作用：...”，不要只写空泛标题。
- 方法级 docstring 写清作用、参数、返回值和关键约束。
- 关键流程必须补行注释，重点解释“为什么这样做”或“这一步防什么坑”。
- 禁止空话注释，例如“处理主流程”“相关逻辑”“对象”“结果”。
- 有真实运行流程的模块应补关键日志，至少覆盖入口开始、关键分支、失败、完成。
