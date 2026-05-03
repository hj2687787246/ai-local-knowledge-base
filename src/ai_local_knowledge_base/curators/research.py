"""当前文件作用：把研究主题生成受控的 candidate Wiki 页面。"""

from __future__ import annotations

import re
from datetime import date
from pathlib import Path


DEFAULT_RESEARCH_KEYWORDS = {
    "llm wiki": [
        "LLM Wiki",
        "knowledge OS for AI agents",
        "private knowledge base for coding agents",
        "knowledge provenance LLM",
        "AI 编程私域知识",
    ],
    "coding agent": [
        "coding agent knowledge feedback loop",
        "AI coding private knowledge base",
        "agent memory knowledge distillation",
        "AI agent self learning workflow",
        "context engineering for coding agents",
    ],
    "knowledge feedback": [
        "knowledge feedback loop for AI agents",
        "external research to knowledge base workflow",
        "coding assistant knowledge capture",
        "agent experience replay knowledge base",
    ],
    "rag": [
        "future of RAG",
        "long context vs RAG",
        "GraphRAG",
        "Adaptive RAG",
        "RAG evaluation production",
    ],
    "latency": [
        "LLM latency optimization fast model routing",
        "prompt caching structured planner",
        "fast slow model fallback architecture",
        "intent router latency optimization",
        "structured output planner cache",
    ],
    "planner": [
        "LLM query planner fast model fallback",
        "structured output intent router",
        "query plan cache agent architecture",
        "router model latency optimization",
    ],
    "graphrag": [
        "Microsoft GraphRAG",
        "From Local to Global GraphRAG",
        "knowledge graph RAG",
        "community summary GraphRAG",
    ],
}


def run_research_topic(
    knowledge_root: Path | str,
    *,
    topic: str,
    run_date: str | None = None,
) -> list[Path]:
    """为研究主题生成 source_index 和 research candidate 页面。"""

    root = Path(knowledge_root)
    slug = _slugify(topic)
    today = run_date or date.today().isoformat()
    source_index_path = root / "wiki" / "source-index" / f"{slug}.md"
    research_path = root / "wiki" / "research" / f"{slug}.md"
    source_index_path.parent.mkdir(parents=True, exist_ok=True)
    research_path.parent.mkdir(parents=True, exist_ok=True)

    keywords = _keywords_for_topic(topic)
    source_index_path.write_text(
        _render_source_index(topic=topic, slug=slug, keywords=keywords, run_date=today),
        encoding="utf-8",
    )
    research_path.write_text(
        _render_research_candidate(topic=topic, slug=slug, keywords=keywords, run_date=today),
        encoding="utf-8",
    )
    return [source_index_path, research_path]


def _keywords_for_topic(topic: str) -> list[str]:
    lowered = topic.lower()
    keywords: list[str] = []
    for trigger, values in DEFAULT_RESEARCH_KEYWORDS.items():
        if trigger in lowered:
            keywords.extend(values)
    if not keywords:
        keywords.append(topic)
    return list(dict.fromkeys(keywords))


def _render_source_index(*, topic: str, slug: str, keywords: list[str], run_date: str) -> str:
    keyword_lines = [f"- {keyword}" for keyword in keywords]
    return "\n".join(
        [
            "---",
            "schema_version: llm-wiki-page-v1",
            f"title: {topic} source index",
            "page_type: source_index",
            "status: candidate",
            "confidence: low",
            "freshness: check-before-implementation",
            "source_type: synthesized",
            "provenance: [docs/llm-wiki-knowledge-os.md]",
            f"updated_at: {run_date}",
            f"tags: [{slug}, research, source-index]",
            "---",
            "",
            f"# {topic} source index",
            "",
            "## 用途",
            "",
            "这是一份研究资料源索引，只能作为选题和采集入口，不能直接作为 approved 技术结论。",
            "",
            "## 待采集关键词",
            "",
            *keyword_lines,
            "",
        ]
    )


def _render_research_candidate(*, topic: str, slug: str, keywords: list[str], run_date: str) -> str:
    keyword_lines = [f"- {keyword}" for keyword in keywords]
    return "\n".join(
        [
            "---",
            "schema_version: llm-wiki-page-v1",
            f"title: {topic} research candidate",
            "page_type: research",
            "status: candidate",
            "confidence: low",
            "freshness: check-before-implementation",
            "source_type: synthesized",
            "provenance: [docs/llm-wiki-knowledge-os.md]",
            f"updated_at: {run_date}",
            f"tags: [{slug}, research]",
            "---",
            "",
            f"# {topic} research candidate",
            "",
            "## 当前结论",
            "",
            "这是 Research 模式生成的候选研究页。它需要继续补官方文档、论文、源码或项目验证后，才能升级为 approved。",
            "",
            "## 关键词种子",
            "",
            *keyword_lines,
            "",
            "## 升级条件",
            "",
            "- 至少补齐一个强 provenance。",
            "- 通过 wiki lint。",
            "- 明确是否存在 contradicted_by 或 supersedes 关系。",
            "",
        ]
    )


def _slugify(text: str) -> str:
    lowered = text.strip().lower()
    slug = re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "-", lowered).strip("-")
    return slug or "research"
