---
schema_version: llm-wiki-page-v1
title: prompt runtime dynamic few-shot context engineering research candidate
page_type: research
status: candidate
confidence: low
freshness: check-before-implementation
source_type: official
provenance: [docs/llm-wiki-knowledge-os.md]
updated_at: 2026-05-03
tags: [prompt-runtime, dynamic-few-shot, context-engineering, structured-output, research]
---

# prompt runtime dynamic few-shot context engineering research candidate

## 当前结论

生产级 AI 应用的提示词不应把所有规则和 few-shot 静态写进一个长 prompt。更稳的形态是：

1. 静态 prompt 作为协议，保留任务、边界、输出格式和硬约束。
2. few-shot 作为结构化资产管理，区分 `candidate / approved / discarded`。
3. 运行时根据任务、route、retrieval intent、上下文信号选择少量 approved examples。
4. 每次模型调用记录 prompt version、选中样例、上下文来源和 token 估算。
5. 失败样本先归因，再通过评估矩阵晋升或丢弃，避免坏 case 直接污染长期 prompt。

## 外部来源

- https://platform.openai.com/docs/guides/prompt-engineering/strategy-guidance
- https://cookbook.openai.com/examples/structured_outputs_intro
- https://docs.langchain.com/langsmith/prompt-template-format
- https://api.python.langchain.com/en/latest/prompts/langchain_core.prompts.few_shot.FewShotPromptTemplate.html
- https://langchain-5e9cc07a.mintlify.app/oss/python/langchain/context-engineering

## Agent 项目采用点

- Query Planner 静态 prompt 移除大块 `<examples>`。
- `prompts/registry.yml` 记录 prompt version、schema、eval suite 和 few-shot source。
- `prompt_assets/few_shots/query_planner.yml` 保存 approved / candidate 样例。
- `agent/prompting/runtime.py` 负责运行时组装和 trace metadata。

## 关键词种子

- prompt runtime registry dynamic few-shot
- context engineering prompt assembly examples selector
- structured output schema prompt governance
- LLM query planner dynamic few-shot selector
- prompt version eval suite rollback
- candidate approved few-shot governance

## 升级条件

- 继续补一到两个成熟开源项目的 prompt asset / eval 案例。
- 通过 wiki lint。
- 用 Agent 项目后续 GroundedQA / BoundedAgent 接入结果补充二次验证。
