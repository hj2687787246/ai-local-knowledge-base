"""当前文件作用：提供 Markdown 知识库的只读检索和安全读取能力。"""

from __future__ import annotations

import re
import math
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Sequence

from ai_local_knowledge_base.storage.manifest import (
    DEFAULT_EXCLUDE_PATTERNS,
    detect_stale_records,
    load_manifest_records,
    scan_markdown_files,
)
from ai_local_knowledge_base.storage.manifest import _is_excluded
from ai_local_knowledge_base.storage.text_safety import detect_prompt_injection_flags


TOKEN_RE = re.compile(r"[a-zA-Z0-9_\-]+|[\u4e00-\u9fff]+")
RRF_K = 60
RRF_SCORE_SCALE = 100.0
RAW_SCORE_BONUS_WEIGHT = 0.25
INDEX_CANDIDATE_POOL_MIN = 160
INDEX_CANDIDATE_POOL_MULTIPLIER = 4
CONFIDENCE_ORDER = {"unknown": 0, "low": 1, "medium": 2, "high": 3}
CONFIDENCE_WEIGHT = {"unknown": 0.0, "low": 0.05, "medium": 0.15, "high": 0.3}
STATUS_WEIGHT = {"candidate": -0.2, "draft": 0.0, "unknown": 0.0, "approved": 0.2}
SOURCE_TYPE_WEIGHT = {"official": 0.25, "project": 0.2, "decision": 0.18, "github": 0.1, "paper": 0.08, "hn": 0.02}
FRESHNESS_WEIGHT = {"current": 0.15, "stable": 0.12, "check-before-implementation": 0.05, "unknown": 0.0, "stale": -0.5}
RECENCY_SCORE_SCALE = 0.35
RECENCY_WINDOW_DAYS = 90
EXACT_IDENTIFIER_BONUS = 2.5
GENERIC_IDENTIFIER_TOKENS = {
    "agent",
    "ai",
    "api",
    "app",
    "base",
    "candidate",
    "card",
    "cards",
    "codex",
    "daily",
    "docs",
    "eval",
    "final",
    "github",
    "json",
    "knowledge",
    "local",
    "mcp",
    "rag",
    "readme",
    "source",
    "sources",
    "status",
    "tool",
    "wiki",
}
ENTITY_LOOKUP_INTENT_TOKENS = {
    "candidate",
    "github",
    "project",
    "repo",
    "source",
    "source_type",
    "url",
    "仓库",
    "候选",
    "来源",
    "项目",
}
QUERY_TYPE_PAGE_WEIGHTS = {
    "architecture": {"architecture": 1.2, "decision": 0.8, "comparison": 0.7},
    "practice": {"practice": 1.0, "pitfall": 0.7, "runbook": 0.5},
    "research": {"research": 0.9, "source_index": 0.6, "comparison": 0.4},
    "troubleshooting": {"pitfall": 1.0, "runbook": 0.8, "practice": 0.4},
}
GOVERNANCE_ROOT_DOCS = {"ai-local-knowledge-base-final-plan.md", "README.md"}
GOVERNANCE_INTENT_TOKENS = {
    "架构",
    "路线",
    "方案",
    "最终",
    "形态",
    "验收",
    "门禁",
    "评估",
    "指标",
    "质量",
    "边界",
    "规则",
    "原则",
    "目录",
    "分别",
    "覆盖",
    "不能",
    "不应",
    "默认",
    "来源",
    "复用",
    "确认",
    "安全",
    "敏感",
}
QUERY_EXPANSIONS = {
    "知识库": (
        "rag",
        "retrieval-augmented-generation",
        "retrieval augmented generation",
        "检索增强生成",
        "文档问答",
        "资料问答",
        "企业知识库",
        "knowledge base",
    ),
    "企业知识库": (
        "知识库",
        "rag",
        "检索增强生成",
        "文档问答",
        "knowledge base",
    ),
    "文档问答": (
        "知识库",
        "rag",
        "检索增强生成",
        "retrieval-augmented-generation",
        "question-answering",
    ),
    "资料问答": (
        "知识库",
        "rag",
        "检索增强生成",
        "retrieval-augmented-generation",
    ),
    "检索增强生成": (
        "rag",
        "retrieval-augmented-generation",
        "retrieval augmented generation",
        "知识库",
        "文档问答",
    ),
    "智能体": (
        "agent",
        "ai agent",
        "agentic",
        "tool calling",
        "react",
    ),
    "agent": (
        "智能体",
        "ai agent",
        "agentic",
        "工具调用",
        "react",
        "ReAct",
        "多步骤任务",
    ),
    "ai agent": (
        "智能体",
        "agent",
        "agentic",
        "工具调用",
        "react",
    ),
    "agentic": (
        "智能体",
        "agent",
        "ai agent",
        "工具调用",
        "react",
    ),
    "tool calling": (
        "工具调用",
        "智能体",
        "agent",
        "function calling",
        "react",
    ),
    "大模型": (
        "llm",
        "large language model",
        "model provider",
        "模型适配",
        "结构化输出",
        "流式输出",
    ),
    "模型适配": (
        "llm api",
        "model adapter",
        "fallback",
        "openai compatible",
        "qwen",
        "dashscope",
    ),
    "流式输出": (
        "streaming",
        "streaming response",
        "token streaming",
        "sse",
        "server-sent events",
    ),
    "结构化输出": (
        "structured output",
        "json schema",
        "function calling",
        "tool calling",
    ),
    "评估": (
        "evaluation",
        "eval",
        "benchmark",
        "langsmith",
        "answer quality",
    ),
    "可观测性": (
        "observability",
        "tracing",
        "trace",
        "langsmith",
        "logging",
    ),
    "部署": (
        "deployment",
        "docker",
        "production",
        "ops",
        "monitoring",
    ),
    "成本": (
        "cost",
        "latency",
        "rate limit",
        "retry",
        "token budget",
    ),
    "提示注入": (
        "prompt injection",
        "security",
        "safety",
        "untrusted content",
    ),
    "前端聊天": (
        "chat ui",
        "sse",
        "websocket",
        "streaming response",
        "reference display",
    ),
}


@dataclass(frozen=True)
class SearchFilters:
    """检索 metadata filter。

    :param tags: 结果必须至少包含其中一个标签；空表示不过滤。
    :param source_types: 允许的来源类型；空表示不过滤。
    :param statuses: 允许的卡片状态；空表示不过滤。
    :param freshness: 允许的新鲜度状态；空表示不过滤。
    :param min_confidence: 最低可信度，支持 low、medium、high；空表示不过滤。
    :param path_prefixes: 允许的路径前缀；空表示不过滤。
    """

    tags: tuple[str, ...] = ()
    source_types: tuple[str, ...] = ()
    statuses: tuple[str, ...] = ()
    freshness: tuple[str, ...] = ()
    min_confidence: str = ""
    path_prefixes: tuple[str, ...] = ()


@dataclass(frozen=True)
class SearchResult:
    """单条检索结果。

    :param relative_path: 相对知识库根目录的 POSIX 路径。
    :param title: 文档标题。
    :param excerpt: 命中片段。
    :param source: 来源 URL 或来源路径。
    :param source_url: 外部来源 URL。
    :param source_path: 本地来源路径。
    :param source_type: 来源类型，例如 official、github、paper、hn、project。
    :param updated_at: 更新时间。
    :param confidence: 可信度。
    :param status: 卡片状态，例如 candidate、approved。
    :param freshness: 知识新鲜度。
    :param score: 简单词项命中分。
    :param rerank_score: 全文召回后的 metadata/意图/新鲜度重排分。
    :param tags: frontmatter 中的标签。
    :param matched_by: 命中方式，例如 sqlite_fts 或 markdown_scan。
    :param retrieval_channels: 实际参与召回和排序的通道。
    :param safety_flags: 资料安全标记，例如提示注入短语。
    :param index_status: 索引状态，例如 fresh、missing、stale。
    :param page_type: LLM Wiki 页面类型，普通卡片为 unknown。
    """

    relative_path: str
    title: str
    excerpt: str
    source: str
    source_url: str
    source_path: str
    source_type: str
    updated_at: str
    confidence: str
    status: str
    freshness: str
    score: float
    rerank_score: float
    tags: tuple[str, ...]
    matched_by: str
    retrieval_channels: tuple[str, ...]
    safety_flags: tuple[str, ...]
    index_status: str
    page_type: str = "unknown"


def search_kb(
    knowledge_root: Path | str,
    query: str,
    *,
    top_k: int = 5,
    exclude_patterns: Sequence[str] | None = None,
    filters: SearchFilters | None = None,
    query_type: str = "",
) -> list[SearchResult]:
    """搜索 Markdown 知识库。

    :param knowledge_root: Markdown 知识库根目录。
    :param query: 用户检索问题。
    :param top_k: 返回结果数量上限。
    :param exclude_patterns: 可选排除规则。
    :return: 按得分降序排列的检索结果。
    """

    root = Path(knowledge_root).resolve()
    expanded_query = _expand_query(query)
    query_tokens = _tokenize(query)
    tokens = _tokenize(expanded_query)
    if not tokens:
        return []

    active_filters = filters or SearchFilters()
    index_status = _index_status(root)
    sqlite_path = _default_sqlite_path(root)
    if sqlite_path.is_file() and index_status == "fresh":
        from ai_local_knowledge_base.storage.sqlite_index import search_sqlite_index

        candidate_pool_size = _candidate_pool_size(top_k)
        sqlite_rows = search_sqlite_index(
            sqlite_path,
            expanded_query,
            top_k=candidate_pool_size,
            filters=active_filters,
        )
        sqlite_results = [
            _with_rerank(
                SearchResult(
                    relative_path=result.relative_path,
                    title=result.title,
                    excerpt=result.excerpt,
                    source=result.source,
                    source_url=result.source_url,
                    source_path=result.source_path,
                    source_type=result.source_type,
                    updated_at=result.updated_at,
                    confidence=result.confidence,
                    status=result.status,
                    freshness=result.freshness,
                    score=_channel_score(rank, result.score),
                    rerank_score=_channel_score(rank, result.score),
                    tags=result.tags,
                    matched_by=result.matched_by,
                    retrieval_channels=(result.matched_by,),
                    safety_flags=result.safety_flags,
                    index_status=index_status,
                    page_type=result.page_type,
                ),
                tokens,
                identifier_tokens=query_tokens,
                query_type=query_type,
            )
            for rank, result in enumerate(sqlite_rows, start=1)
        ]
        candidates = _merge_candidates(sqlite_results)

        return [
            result
            for result in _sort_results(candidates.values())
            if _matches_filters(result, active_filters)
        ][:top_k]

    results: list[SearchResult] = []
    for path in scan_markdown_files(root, exclude_patterns or DEFAULT_EXCLUDE_PATTERNS):
        result = _result_from_markdown(
            path,
            root,
            tokens,
            score=-1,
            matched_by="markdown_scan",
            index_status=index_status,
            retrieval_channels=("markdown_scan",),
        )
        score = _score(tokens, " ".join([result.title, " ".join(result.tags), read_card(root, result.relative_path)]).lower())
        if score <= 0:
            continue
        result = _with_rerank(
            _replace_score(result, score),
            tokens,
            identifier_tokens=query_tokens,
            query_type=query_type,
        )
        if not _matches_filters(result, active_filters):
            continue
        results.append(result)

    return _sort_results(results)[:top_k]


def _expand_query(query: str) -> str:
    """按本地同义词表扩展检索问题，补齐中文术语和英文技术词之间的桥。"""

    terms = [query]
    lowered_query = query.lower()
    for trigger, expansions in QUERY_EXPANSIONS.items():
        trigger_lowered = trigger.lower()
        if trigger in query or trigger_lowered in lowered_query:
            terms.extend(expansions)
    return " ".join(dict.fromkeys(term for term in terms if term.strip()))


def _rrf_score(rank: int, *, k: int = RRF_K) -> float:
    """计算单路召回排名的 Reciprocal Rank Fusion 分数。"""

    return RRF_SCORE_SCALE / (k + rank)


def _channel_score(rank: int, raw_score: float) -> float:
    """融合单路 rank 和原始相关性，避免 RRF 抹平同一通道内的强弱差异。"""

    return _rrf_score(rank) + RAW_SCORE_BONUS_WEIGHT * math.log1p(max(raw_score, 0.0))


def _candidate_pool_size(top_k: int) -> int:
    """给最终 rerank 预留稳定候选池，避免候选卡片在底层通道过早截断治理文档。"""

    return max(top_k * INDEX_CANDIDATE_POOL_MULTIPLIER, top_k, INDEX_CANDIDATE_POOL_MIN)


def _result_from_markdown(
    path: Path,
    root: Path,
    tokens: tuple[str, ...],
    *,
    score: float,
    matched_by: str,
    index_status: str,
    retrieval_channels: tuple[str, ...],
) -> SearchResult:
    text = path.read_text(encoding="utf-8")
    metadata, body = _split_frontmatter(text)
    relative_path = path.relative_to(root).as_posix()
    title = metadata.get("title") or _extract_heading(body) or path.stem
    tags = tuple(_parse_tags(metadata.get("tags", "")))
    source_url, source_path, source = _resolve_sources(metadata, relative_path)
    resolved_score = score if score >= 0 else _score(tokens, " ".join([title, " ".join(tags), body]).lower())
    return SearchResult(
        relative_path=relative_path,
        title=title,
        excerpt=_build_excerpt(body, tokens),
        source=source,
        source_url=source_url,
        source_path=source_path,
        source_type=_metadata_value(metadata, "source_type", _infer_source_type(source_url or source_path or relative_path)),
        updated_at=metadata.get("updated_at", _file_date(path)),
        confidence=_metadata_value(metadata, "confidence", "unknown"),
        status=_metadata_value(metadata, "status", "unknown"),
        freshness=_metadata_value(metadata, "freshness", "unknown"),
        score=resolved_score,
        rerank_score=resolved_score,
        tags=tags,
        matched_by=matched_by,
        retrieval_channels=retrieval_channels,
        safety_flags=detect_prompt_injection_flags(text),
        index_status=index_status,
        page_type=_metadata_value(metadata, "page_type", "unknown"),
    )


def _merge_candidates(results: list[SearchResult]) -> dict[str, SearchResult]:
    candidates: dict[str, SearchResult] = {}
    for result in results:
        current = candidates.get(result.relative_path)
        if current is None or result.rerank_score > current.rerank_score:
            candidates[result.relative_path] = result
    return candidates


def _add_channel(result: SearchResult, channel: str, score: float, *, matched_by: str) -> SearchResult:
    channels = tuple(dict.fromkeys((*result.retrieval_channels, channel)))
    return SearchResult(
        relative_path=result.relative_path,
        title=result.title,
        excerpt=result.excerpt,
        source=result.source,
        source_url=result.source_url,
        source_path=result.source_path,
        source_type=result.source_type,
        updated_at=result.updated_at,
        confidence=result.confidence,
        status=result.status,
        freshness=result.freshness,
        score=score,
        rerank_score=result.rerank_score,
        tags=result.tags,
        matched_by=matched_by,
        retrieval_channels=channels,
        safety_flags=result.safety_flags,
        index_status=result.index_status,
        page_type=result.page_type,
    )


def _replace_score(result: SearchResult, score: float) -> SearchResult:
    return _add_channel(result, result.matched_by, score, matched_by=result.matched_by)


def _with_rerank(
    result: SearchResult,
    tokens: tuple[str, ...],
    *,
    identifier_tokens: tuple[str, ...] | None = None,
    query_type: str = "",
) -> SearchResult:
    exact_identifier_tokens = identifier_tokens if identifier_tokens is not None else tokens
    rerank_score = (
        result.score
        + _metadata_bonus(result)
        + _title_bonus(result.title, tokens)
        + _exact_identifier_bonus(result, exact_identifier_tokens)
        + _path_intent_bonus(result.relative_path, tokens)
        + _query_type_bonus(result.page_type, query_type)
        + _recency_bonus(result.updated_at)
    )
    return SearchResult(
        relative_path=result.relative_path,
        title=result.title,
        excerpt=result.excerpt,
        source=result.source,
        source_url=result.source_url,
        source_path=result.source_path,
        source_type=result.source_type,
        updated_at=result.updated_at,
        confidence=result.confidence,
        status=result.status,
        freshness=result.freshness,
        score=result.score,
        rerank_score=rerank_score,
        tags=result.tags,
        matched_by=result.matched_by,
        retrieval_channels=result.retrieval_channels,
        safety_flags=result.safety_flags,
        index_status=result.index_status,
        page_type=result.page_type,
    )


def _metadata_bonus(result: SearchResult) -> float:
    return (
        CONFIDENCE_WEIGHT.get(result.confidence, 0.0)
        + STATUS_WEIGHT.get(result.status, 0.0)
        + SOURCE_TYPE_WEIGHT.get(result.source_type, 0.0)
        + FRESHNESS_WEIGHT.get(result.freshness, 0.0)
    )


def _title_bonus(title: str, tokens: tuple[str, ...]) -> float:
    lowered = title.lower()
    return sum(0.05 for token in tokens if token in lowered)


def _exact_identifier_bonus(result: SearchResult, tokens: tuple[str, ...]) -> float:
    """具体实体查询优先精确命中的卡片，避免被泛化治理资料的高频词淹没。"""

    if not _has_entity_lookup_intent(tokens):
        return 0.0
    identifiers = _specific_identifier_tokens(tokens)
    if not identifiers:
        return 0.0
    fields = " ".join(
        [
            result.title,
            result.relative_path,
            result.source_url,
            result.source_path,
            " ".join(result.tags),
        ]
    )
    field_tokens = set(_tokenize(fields))
    return sum(EXACT_IDENTIFIER_BONUS for token in identifiers if token in field_tokens)


def _has_entity_lookup_intent(tokens: tuple[str, ...]) -> bool:
    return bool(set(tokens).intersection(ENTITY_LOOKUP_INTENT_TOKENS))


def _specific_identifier_tokens(tokens: tuple[str, ...]) -> tuple[str, ...]:
    return tuple(
        token
        for token in tokens
        if re.fullmatch(r"[a-z0-9][a-z0-9_-]{2,}", token)
        and not token.isdigit()
        and token not in GENERIC_IDENTIFIER_TOKENS
    )


def _path_intent_bonus(relative_path: str, tokens: tuple[str, ...]) -> float:
    """根据查询意图给特殊知识资产目录轻量加权，避免日报和模板被候选卡片淹没。"""

    token_set = set(tokens)
    lowered_path = relative_path.lower()
    bonus = 0.0
    if lowered_path.startswith("daily/") and token_set.intersection({"日报", "sources", "json", "failed_sources", "失败"}):
        bonus += 2.0
        bonus += _daily_topic_bonus(lowered_path, token_set)
    if lowered_path.startswith("templates/") and token_set.intersection({"模板", "template", "知识卡片", "卡片", "编码前"}):
        bonus += 2.0
    if token_set.intersection(GOVERNANCE_INTENT_TOKENS):
        if lowered_path in GOVERNANCE_ROOT_DOCS or lowered_path.startswith("docs/"):
            bonus += 0.9
        elif lowered_path.startswith("decisions/"):
            bonus += 0.7
    return bonus


def _query_type_bonus(page_type: str, query_type: str) -> float:
    """按查询类型提升对应 Wiki 页面，避免架构问题被候选卡片淹没。"""

    if not query_type:
        return 0.0
    return QUERY_TYPE_PAGE_WEIGHTS.get(query_type, {}).get(page_type, 0.0)


def _daily_topic_bonus(lowered_path: str, token_set: set[str]) -> float:
    """日报目录本身带 topic slug，查询提到具体主题时要优先对应 topic 的日报。"""

    path_parts = lowered_path.split("/")
    if len(path_parts) < 2:
        return 0.0
    topic_terms = {term for term in re.split(r"[-_]+", path_parts[1]) if term}
    return min(len(topic_terms.intersection(token_set)) * 1.0, 2.0)


def _sort_results(results: Sequence[SearchResult]) -> list[SearchResult]:
    return sorted(results, key=lambda result: (-result.rerank_score, _sort_date(result.updated_at), result.relative_path))


def _matches_filters(result: SearchResult, filters: SearchFilters) -> bool:
    if filters.tags and not set(_lower_tuple(filters.tags)).intersection(_lower_tuple(result.tags)):
        return False
    if filters.source_types and result.source_type.lower() not in _lower_tuple(filters.source_types):
        return False
    if filters.statuses and result.status.lower() not in _lower_tuple(filters.statuses):
        return False
    if filters.freshness and result.freshness.lower() not in _lower_tuple(filters.freshness):
        return False
    if filters.path_prefixes and not any(result.relative_path.startswith(prefix) for prefix in filters.path_prefixes):
        return False
    if filters.min_confidence:
        if CONFIDENCE_ORDER.get(result.confidence, 0) < CONFIDENCE_ORDER.get(filters.min_confidence, 0):
            return False
    return True


def _lower_tuple(values: Sequence[str]) -> tuple[str, ...]:
    return tuple(value.lower() for value in values)


def read_card(knowledge_root: Path | str, relative_path: str) -> str:
    """读取知识卡片内容，并阻止路径逃逸。

    :param knowledge_root: Markdown 知识库根目录。
    :param relative_path: 相对知识库根目录的卡片路径。
    :return: UTF-8 文本内容。
    """

    root = Path(knowledge_root).resolve()
    path = (root / relative_path).resolve()
    _ensure_inside_root(path, root)
    normalized_relative_path = path.relative_to(root).as_posix()
    if path.suffix.lower() != ".md":
        raise ValueError(f"Only Markdown knowledge cards can be read: {relative_path}")
    if _is_excluded(normalized_relative_path, DEFAULT_EXCLUDE_PATTERNS):
        raise ValueError(f"Refusing to read excluded knowledge path: {relative_path}")
    if not path.is_file():
        raise FileNotFoundError(f"Knowledge card does not exist: {relative_path}")
    return path.read_text(encoding="utf-8")


def _tokenize(text: str) -> tuple[str, ...]:
    tokens: list[str] = []
    for raw_token in TOKEN_RE.findall(text):
        token = raw_token.lower().strip()
        if not token:
            continue
        tokens.append(token)
        # 中文连续片段用二字粒度补充，避免整句查询和文档短语完全错开。
        if re.fullmatch(r"[\u4e00-\u9fff]+", token) and len(token) > 2:
            tokens.extend(token[index : index + 2] for index in range(0, len(token) - 1))
    return tuple(dict.fromkeys(tokens))


def _score(tokens: tuple[str, ...], haystack: str) -> float:
    score = 0.0
    for token in tokens:
        occurrences = haystack.count(token)
        if occurrences:
            score += 1.0 + min(occurrences, 5) * 0.1
    return score


def _recency_bonus(updated_at: str) -> float:
    """按更新时间给轻量加权，只在相关性接近时把新资料排前。"""

    parsed = _parse_date_prefix(updated_at)
    if parsed is None:
        return 0.0
    today = datetime.now(timezone.utc).date()
    age_days = max((today - parsed).days, 0)
    if age_days >= RECENCY_WINDOW_DAYS:
        return 0.0
    return (1.0 - (age_days / RECENCY_WINDOW_DAYS)) * RECENCY_SCORE_SCALE


def _sort_date(updated_at: str) -> int:
    parsed = _parse_date_prefix(updated_at)
    return -parsed.toordinal() if parsed is not None else 0


def _parse_date_prefix(value: str) -> datetime.date | None:
    raw = value.strip()
    match = re.match(r"^(\d{4})[-/](\d{1,2})[-/](\d{1,2})", raw)
    if match is None:
        return None
    try:
        year, month, day = (int(part) for part in match.groups())
        return datetime(year, month, day).date()
    except ValueError:
        return None


def _split_frontmatter(text: str) -> tuple[dict[str, str], str]:
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}, text

    for index in range(1, len(lines)):
        if lines[index].strip() == "---":
            metadata = _parse_frontmatter(lines[1:index])
            body = "\n".join(lines[index + 1 :]).lstrip()
            return metadata, body
    return {}, text


def _parse_frontmatter(lines: list[str]) -> dict[str, str]:
    metadata: dict[str, str] = {}
    for line in lines:
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        metadata[key.strip()] = value.strip().strip('"').strip("'")
    return metadata


def _parse_tags(raw_tags: str) -> list[str]:
    cleaned = raw_tags.strip()
    if cleaned.startswith("[") and cleaned.endswith("]"):
        cleaned = cleaned[1:-1]
    return [tag.strip().strip('"').strip("'") for tag in cleaned.split(",") if tag.strip()]


def _extract_heading(body: str) -> str | None:
    for line in body.splitlines():
        stripped = line.strip()
        if stripped.startswith("# "):
            return stripped[2:].strip()
    return None


def _build_excerpt(body: str, tokens: tuple[str, ...], window: int = 160) -> str:
    compact_body = re.sub(r"\s+", " ", body).strip()
    lowered = compact_body.lower()
    positions = [lowered.find(token) for token in tokens if lowered.find(token) >= 0]
    if not positions:
        return compact_body[:window]
    start = max(min(positions) - 40, 0)
    return compact_body[start : start + window]


def _ensure_inside_root(path: Path, root: Path) -> None:
    try:
        path.relative_to(root)
    except ValueError as exc:
        raise ValueError(f"Path is outside knowledge root: {path}") from exc


def _file_date(path: Path) -> str:
    return datetime.fromtimestamp(path.stat().st_mtime).date().isoformat()


def _resolve_sources(metadata: dict[str, str], relative_path: str) -> tuple[str, str, str]:
    source_url = metadata.get("source_url", "")
    raw_source = metadata.get("source", "")
    if not source_url and raw_source.startswith(("http://", "https://")):
        source_url = raw_source
    source_path = metadata.get("source_path", "")
    if not source_path and raw_source and not raw_source.startswith(("http://", "https://")):
        source_path = raw_source
    if not source_path:
        source_path = relative_path
    source = source_url or raw_source or source_path or relative_path
    return source_url, source_path, source


def _metadata_value(metadata: dict[str, str], key: str, default: str) -> str:
    value = metadata.get(key, "").strip()
    return value or default


def _infer_source_type(source: str) -> str:
    lowered = source.lower()
    if "github.com" in lowered:
        return "github"
    if "arxiv.org" in lowered:
        return "paper"
    if "ycombinator.com" in lowered or "news.ycombinator.com" in lowered:
        return "hn"
    if lowered.startswith("http://") or lowered.startswith("https://"):
        return "official"
    if lowered.startswith("decisions/"):
        return "decision"
    if lowered.startswith("project-notes/"):
        return "project"
    return "unknown"


def _default_sqlite_path(root: Path) -> Path:
    return root / "index" / "sqlite" / "kb.sqlite3"


def _default_manifest_path(root: Path) -> Path:
    return root / "index" / "manifests" / "manifest.json"


def _index_status(root: Path) -> str:
    sqlite_path = _default_sqlite_path(root)
    manifest_path = _default_manifest_path(root)
    if not sqlite_path.is_file():
        return "missing"
    try:
        from ai_local_knowledge_base.storage.sqlite_index import sqlite_index_schema_status

        schema_status = sqlite_index_schema_status(sqlite_path)
    except (OSError, ValueError):
        schema_status = "schema_refresh_required"
    if schema_status != "current":
        return schema_status
    if not manifest_path.is_file():
        return "unknown"
    try:
        records = load_manifest_records(manifest_path)
        checked = detect_stale_records(records, root)
    except (OSError, ValueError):
        return "unknown"
    if any(record.index_status != "fresh" for record in checked):
        return "stale"
    return "fresh"
