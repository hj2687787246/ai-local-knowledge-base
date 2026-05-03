"""当前文件作用：维护可重建的轻量本地向量派生索引。"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

from ai_local_knowledge_base.retrieval.search import (
    CONFIDENCE_ORDER,
    SearchFilters,
    _extract_heading,
    _file_date,
    _infer_source_type,
    _metadata_value,
    _parse_tags,
    _resolve_sources,
    _split_frontmatter,
    _tokenize,
)
from ai_local_knowledge_base.storage.embeddings import (
    DASHSCOPE_OPENAI_COMPATIBLE_BASE,
    LOCAL_TOKEN_PROVIDER,
    DashScopeEmbeddingSettings,
    EmbeddingBackendError,
    embed_texts_with_dashscope,
)
from ai_local_knowledge_base.storage.manifest import DEFAULT_EXCLUDE_PATTERNS, scan_markdown_files


VECTOR_SCHEMA_VERSION = "ai-local-kb-vector-v1"


@dataclass(frozen=True)
class VectorSearchResult:
    """轻量向量检索结果。

    :param relative_path: 相对知识库根目录路径。
    :param title: 文档标题。
    :param score: 余弦相似度。
    """

    relative_path: str
    title: str
    score: float


def rebuild_vector_index(
    knowledge_root: Path | str,
    index_path: Path | str,
    *,
    embedding_model: str,
    embedding_provider: str = LOCAL_TOKEN_PROVIDER,
    embedding_dimension: int = 0,
    embedding_api_base: str = DASHSCOPE_OPENAI_COMPATIBLE_BASE,
    embedding_api_key_env: str = "DASHSCOPE_API_KEY",
    embedding_batch_size: int = 10,
    embedding_fallback_provider: str = LOCAL_TOKEN_PROVIDER,
    exclude_patterns: Sequence[str] | None = None,
) -> dict[str, int | str]:
    """从 Markdown 重建轻量向量索引。

    :param knowledge_root: Markdown 知识库根目录。
    :param index_path: JSON 向量索引路径。
    :param embedding_model: 向量表示模型或本地算法标识。
    :param embedding_provider: 向量后端，支持 local-token-v1 或 dashscope。
    :param embedding_dimension: dense vector 维度；0 表示模型默认。
    :param embedding_api_base: embedding API base，不包含具体接口路径。
    :param embedding_api_key_env: 存放 API Key 的环境变量名。
    :param embedding_batch_size: 单次 embedding 请求文本数量。
    :param embedding_fallback_provider: embedding 后端不可用时的兜底后端。
    :param exclude_patterns: 扫描排除规则。
    :return: 索引统计信息。
    """

    root = Path(knowledge_root).resolve()
    documents: list[dict[str, object]] = []
    document_texts: list[str] = []
    for markdown_file in scan_markdown_files(root, exclude_patterns or DEFAULT_EXCLUDE_PATTERNS):
        text = markdown_file.read_text(encoding="utf-8")
        metadata, body = _split_frontmatter(text)
        title = metadata.get("title") or _extract_heading(body) or markdown_file.stem
        relative_path = markdown_file.relative_to(root).as_posix()
        source_url, source_path, _source = _resolve_sources(metadata, relative_path)
        documents.append(
            {
                "relative_path": relative_path,
                "title": title,
                "source_type": _metadata_value(metadata, "source_type", _infer_source_type(source_url or source_path or relative_path)),
                "updated_at": metadata.get("updated_at", _file_date(markdown_file)),
                "confidence": _metadata_value(metadata, "confidence", "unknown"),
                "status": _metadata_value(metadata, "status", "unknown"),
                "freshness": _metadata_value(metadata, "freshness", "unknown"),
                "page_type": _metadata_value(metadata, "page_type", "unknown"),
                "tags": _parse_tags(metadata.get("tags", "")),
            }
        )
        document_texts.append(f"{title}\n{body}")

    provider = embedding_provider
    vector_type = "term-frequency"
    vectors: list[dict[str, int] | list[float]]
    if provider == "dashscope":
        try:
            vectors = embed_texts_with_dashscope(
                document_texts,
                DashScopeEmbeddingSettings(
                    model=embedding_model,
                    dimension=embedding_dimension,
                    api_base=embedding_api_base,
                    api_key_env=embedding_api_key_env,
                    batch_size=embedding_batch_size,
                ),
            )
            vector_type = "dense"
        except EmbeddingBackendError:
            if embedding_fallback_provider != LOCAL_TOKEN_PROVIDER:
                raise
            provider = LOCAL_TOKEN_PROVIDER
            vectors = [_term_vector(text) for text in document_texts]
    elif provider == LOCAL_TOKEN_PROVIDER:
        provider = LOCAL_TOKEN_PROVIDER
        vectors = [_term_vector(text) for text in document_texts]
    else:
        raise ValueError(f"Unsupported embedding provider: {embedding_provider}")

    for document, vector in zip(documents, vectors):
        document["vector"] = vector

    payload = {
        "schema_version": VECTOR_SCHEMA_VERSION,
        "embedding_provider": provider,
        "requested_embedding_provider": embedding_provider,
        "embedding_model": embedding_model if provider == "dashscope" else LOCAL_TOKEN_PROVIDER,
        "embedding_dimension": embedding_dimension if provider == "dashscope" else 0,
        "embedding_api_base": embedding_api_base,
        "embedding_api_key_env": embedding_api_key_env,
        "vector_type": vector_type,
        "document_count": len(documents),
        "documents": documents,
    }
    path = Path(index_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"document_count": len(documents), "vector_path": str(path), "embedding_provider": provider}


def search_vector_index(
    index_path: Path | str,
    query: str,
    *,
    top_k: int = 5,
    filters: SearchFilters | None = None,
) -> list[VectorSearchResult]:
    """搜索轻量向量索引。

    :param index_path: JSON 向量索引路径。
    :param query: 检索问题。
    :param top_k: 返回数量。
    :param filters: metadata filter，索引含 metadata 时在候选截断前执行。
    :return: 检索结果。
    """

    payload = json.loads(Path(index_path).read_text(encoding="utf-8"))
    if payload.get("schema_version") != VECTOR_SCHEMA_VERSION:
        raise ValueError(f"Unsupported vector index schema: {payload.get('schema_version')}")

    vector_type = str(payload.get("vector_type", "term-frequency"))
    if vector_type == "dense":
        query_vector: dict[str, int] | list[float] = _dense_query_vector(payload, query)
    else:
        query_vector = _term_vector(query)
    active_filters = filters or SearchFilters()
    results: list[VectorSearchResult] = []
    for document in payload.get("documents", []):
        if not _document_matches_filters(document, active_filters):
            continue
        if vector_type == "dense":
            score = _dense_cosine(query_vector, document.get("vector", []))
        else:
            score = _term_cosine(query_vector, document.get("vector", {}))
        if score <= 0:
            continue
        results.append(
            VectorSearchResult(
                relative_path=str(document["relative_path"]),
                title=str(document["title"]),
                score=score,
            )
        )
    return sorted(results, key=lambda result: (-result.score, result.relative_path))[:top_k]


def _document_matches_filters(document: dict[str, object], filters: SearchFilters) -> bool:
    if filters.tags:
        tags = tuple(str(tag).lower() for tag in document.get("tags", []))
        if not set(tag.lower() for tag in filters.tags).intersection(tags):
            return False
    if filters.source_types and str(document.get("source_type", "unknown")).lower() not in _lower_tuple(filters.source_types):
        return False
    if filters.statuses and str(document.get("status", "unknown")).lower() not in _lower_tuple(filters.statuses):
        return False
    if filters.freshness and str(document.get("freshness", "unknown")).lower() not in _lower_tuple(filters.freshness):
        return False
    if filters.path_prefixes and not any(str(document.get("relative_path", "")).startswith(prefix) for prefix in filters.path_prefixes):
        return False
    if filters.min_confidence:
        confidence = str(document.get("confidence", "unknown")).lower()
        if CONFIDENCE_ORDER.get(confidence, 0) < CONFIDENCE_ORDER.get(filters.min_confidence.lower(), 0):
            return False
    return True


def _lower_tuple(values: Sequence[str]) -> tuple[str, ...]:
    return tuple(value.lower() for value in values)


def _term_vector(text: str) -> dict[str, int]:
    vector: dict[str, int] = {}
    for token in _tokenize(text):
        vector[token] = vector.get(token, 0) + 1
    return vector


def _dense_query_vector(payload: dict[str, object], query: str) -> list[float]:
    provider = str(payload.get("embedding_provider", LOCAL_TOKEN_PROVIDER))
    if provider != "dashscope":
        raise ValueError(f"Unsupported dense vector provider: {provider}")
    vectors = embed_texts_with_dashscope(
        [query],
        DashScopeEmbeddingSettings(
            model=str(payload.get("embedding_model", "")),
            dimension=int(payload.get("embedding_dimension", 0)),
            api_base=str(payload.get("embedding_api_base", DASHSCOPE_OPENAI_COMPATIBLE_BASE)),
            api_key_env=str(payload.get("embedding_api_key_env", "DASHSCOPE_API_KEY")),
            batch_size=1,
        ),
    )
    return vectors[0]


def _dense_cosine(left: object, right: object) -> float:
    if not isinstance(left, list) or not isinstance(right, list):
        return 0.0
    if not left or not right or len(left) != len(right):
        return 0.0
    left_values = [float(value) for value in left]
    right_values = [float(value) for value in right]
    numerator = sum(left_value * right_value for left_value, right_value in zip(left_values, right_values))
    left_norm = math.sqrt(sum(value * value for value in left_values))
    right_norm = math.sqrt(sum(value * value for value in right_values))
    if left_norm == 0 or right_norm == 0:
        return 0.0
    return numerator / (left_norm * right_norm)


def _term_cosine(left: dict[str, int] | object, right: object) -> float:
    if not isinstance(left, dict) or not isinstance(right, dict):
        return 0.0
    if not left or not right:
        return 0.0
    common = set(left).intersection(right)
    numerator = sum(left[token] * right[token] for token in common)
    left_norm = math.sqrt(sum(value * value for value in left.values()))
    right_norm = math.sqrt(sum(value * value for value in right.values()))
    if left_norm == 0 or right_norm == 0:
        return 0.0
    return numerator / (left_norm * right_norm)
