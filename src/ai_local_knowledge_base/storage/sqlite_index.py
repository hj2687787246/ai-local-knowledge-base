"""当前文件作用：维护可从 Markdown 重建的 SQLite/全文派生索引。"""

from __future__ import annotations

import sqlite3
from contextlib import closing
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
from ai_local_knowledge_base.storage.manifest import DEFAULT_EXCLUDE_PATTERNS, scan_markdown_files, sha256_file
from ai_local_knowledge_base.storage.text_safety import detect_prompt_injection_flags


SQLITE_INDEX_SCHEMA_VERSION = "ai-local-kb-sqlite-v2"
SQLITE_INDEX_REQUIRED_COLUMNS = (
    "relative_path",
    "title",
    "body",
    "source",
    "source_url",
    "source_path",
    "source_type",
    "updated_at",
    "confidence",
    "status",
    "freshness",
    "page_type",
    "tags",
    "safety_flags",
    "sha256",
)


@dataclass(frozen=True)
class SqliteSearchResult:
    """SQLite 检索结果。

    :param relative_path: 相对知识库根目录路径。
    :param title: 文档标题。
    :param excerpt: 命中摘要。
    :param source: 来源。
    :param source_url: 外部来源 URL。
    :param source_path: 本地来源路径。
    :param source_type: 来源类型。
    :param updated_at: 更新时间。
    :param confidence: 可信度。
    :param status: 卡片状态。
    :param freshness: 知识新鲜度。
    :param score: 检索分数。
    :param tags: 文档标签。
    :param matched_by: 命中方式。
    :param safety_flags: 资料安全标记。
    :param page_type: LLM Wiki 页面类型。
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
    tags: tuple[str, ...]
    matched_by: str
    safety_flags: tuple[str, ...]
    page_type: str = "unknown"


def rebuild_sqlite_index(
    knowledge_root: Path | str,
    db_path: Path | str,
    *,
    exclude_patterns: Sequence[str] | None = None,
) -> dict[str, int | str]:
    """从 Markdown 重建 SQLite 索引。

    :param knowledge_root: Markdown 知识库根目录。
    :param db_path: SQLite 数据库路径。
    :param exclude_patterns: 扫描排除规则。
    :return: 索引统计信息。
    """

    root = Path(knowledge_root).resolve()
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.unlink()

    files = scan_markdown_files(root, exclude_patterns or DEFAULT_EXCLUDE_PATTERNS)
    with closing(sqlite3.connect(path)) as conn:
        conn.execute(
            """
            CREATE TABLE documents (
                relative_path TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                body TEXT NOT NULL,
                source TEXT NOT NULL,
                source_url TEXT NOT NULL,
                source_path TEXT NOT NULL,
                source_type TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                confidence TEXT NOT NULL,
                status TEXT NOT NULL,
                freshness TEXT NOT NULL,
                page_type TEXT NOT NULL,
                tags TEXT NOT NULL,
                safety_flags TEXT NOT NULL,
                sha256 TEXT NOT NULL
            )
            """
        )
        fts_enabled = _create_fts_table(conn)
        _write_schema_metadata(conn)

        for markdown_file in files:
            text = markdown_file.read_text(encoding="utf-8")
            metadata, body = _split_frontmatter(text)
            title = metadata.get("title") or _extract_heading(body) or markdown_file.stem
            tags = ",".join(_parse_tags(metadata.get("tags", "")))
            relative_path = markdown_file.relative_to(root).as_posix()
            source_url, source_path, source = _resolve_sources(metadata, relative_path)
            conn.execute(
                """
                INSERT INTO documents
                (relative_path, title, body, source, source_url, source_path, source_type, updated_at, confidence, status, freshness, page_type, tags, safety_flags, sha256)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    relative_path,
                    title,
                    body,
                    source,
                    source_url,
                    source_path,
                    _metadata_value(metadata, "source_type", _infer_source_type(source_url or source_path or relative_path)),
                    metadata.get("updated_at", _file_date(markdown_file)),
                    _metadata_value(metadata, "confidence", "unknown"),
                    _metadata_value(metadata, "status", "unknown"),
                    _metadata_value(metadata, "freshness", "unknown"),
                    _metadata_value(metadata, "page_type", "unknown"),
                    tags,
                    ",".join(detect_prompt_injection_flags(text)),
                    sha256_file(markdown_file),
                ),
            )
            if fts_enabled:
                conn.execute(
                    "INSERT INTO documents_fts(relative_path, title, body, tags) VALUES (?, ?, ?, ?)",
                    (relative_path, title, body, tags),
                )
        conn.commit()

    return {
        "document_count": len(files),
        "sqlite_path": str(path),
        "schema_version": SQLITE_INDEX_SCHEMA_VERSION,
    }


def sqlite_index_schema_status(db_path: Path | str) -> str:
    """检查 SQLite 派生索引是否满足当前检索契约。"""

    path = Path(db_path)
    if not path.is_file():
        return "missing"
    try:
        with closing(sqlite3.connect(path)) as conn:
            if not _has_current_schema_metadata(conn):
                return "schema_refresh_required"
            columns = _document_columns(conn)
            if not set(SQLITE_INDEX_REQUIRED_COLUMNS).issubset(columns):
                return "schema_refresh_required"
    except sqlite3.Error:
        return "schema_refresh_required"
    return "current"


def search_sqlite_index(
    db_path: Path | str,
    query: str,
    *,
    top_k: int = 5,
    filters: SearchFilters | None = None,
) -> list[SqliteSearchResult]:
    """搜索 SQLite 派生索引。

    :param db_path: SQLite 数据库路径。
    :param query: 检索问题。
    :param top_k: 返回数量。
    :param filters: metadata filter，必须在候选截断前执行。
    :return: 检索结果。
    """

    tokens = _tokenize(query)
    if not tokens:
        return []

    active_filters = filters or SearchFilters()
    with closing(sqlite3.connect(db_path)) as conn:
        _ensure_current_schema(conn)
        conn.row_factory = sqlite3.Row
        if _has_fts_table(conn):
            fts_filter_sql, fts_filter_params = _filter_sql(active_filters, table_alias="d")
            rows = conn.execute(
                f"""
                SELECT d.*, bm25(documents_fts) AS rank
                FROM documents_fts
                JOIN documents d ON d.relative_path = documents_fts.relative_path
                WHERE documents_fts MATCH ?
                {fts_filter_sql}
                ORDER BY rank ASC
                LIMIT ?
                """,
                (_fts_query(tokens), *fts_filter_params, top_k),
            ).fetchall()
            if rows:
                return [
                    _row_to_result(row, score=-float(row["rank"]), matched_by="sqlite_fts")
                    for row in rows
                ]

        scan_filter_sql, scan_filter_params = _filter_sql(active_filters)
        rows = conn.execute(f"SELECT * FROM documents WHERE 1=1 {scan_filter_sql}", scan_filter_params).fetchall()
        scored = [(_score_row(row, tokens), row) for row in rows]
        return [
            _row_to_result(row, score=score, matched_by="sqlite_scan")
            for score, row in sorted(scored, key=lambda item: (-item[0], item[1]["relative_path"]))[:top_k]
            if score > 0
        ]


def _create_fts_table(conn: sqlite3.Connection) -> bool:
    try:
        conn.execute(
            "CREATE VIRTUAL TABLE documents_fts USING fts5(relative_path UNINDEXED, title, body, tags)"
        )
        return True
    except sqlite3.OperationalError:
        return False


def _write_schema_metadata(conn: sqlite3.Connection) -> None:
    conn.execute("CREATE TABLE index_metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
    conn.execute(
        "INSERT INTO index_metadata(key, value) VALUES (?, ?)",
        ("schema_version", SQLITE_INDEX_SCHEMA_VERSION),
    )


def _has_current_schema_metadata(conn: sqlite3.Connection) -> bool:
    row = conn.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'index_metadata'"
    ).fetchone()
    if row is None:
        return False
    version_row = conn.execute(
        "SELECT value FROM index_metadata WHERE key = 'schema_version'"
    ).fetchone()
    return version_row is not None and version_row[0] == SQLITE_INDEX_SCHEMA_VERSION


def _document_columns(conn: sqlite3.Connection) -> set[str]:
    return {str(row[1]) for row in conn.execute("PRAGMA table_info(documents)").fetchall()}


def _ensure_current_schema(conn: sqlite3.Connection) -> None:
    if not _has_current_schema_metadata(conn):
        raise ValueError("SQLite derived index schema requires rebuild.")
    if not set(SQLITE_INDEX_REQUIRED_COLUMNS).issubset(_document_columns(conn)):
        raise ValueError("SQLite derived index schema requires rebuild.")


def _has_fts_table(conn: sqlite3.Connection) -> bool:
    row = conn.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'documents_fts'"
    ).fetchone()
    return row is not None


def _fts_query(tokens: tuple[str, ...]) -> str:
    return " ".join('"{}"'.format(token.replace('"', '""')) for token in tokens)


def _score_row(row: sqlite3.Row, tokens: tuple[str, ...]) -> float:
    haystack = " ".join([row["title"], row["body"], row["tags"]]).lower()
    score = 0.0
    for token in tokens:
        if token in haystack:
            score += 1.0
    return score


def _row_to_result(row: sqlite3.Row, *, score: float, matched_by: str) -> SqliteSearchResult:
    body = row["body"]
    excerpt = " ".join(body.split())[:180]
    return SqliteSearchResult(
        relative_path=row["relative_path"],
        title=row["title"],
        excerpt=excerpt,
        source=row["source"],
        source_url=row["source_url"],
        source_path=row["source_path"],
        source_type=row["source_type"],
        updated_at=row["updated_at"],
        confidence=row["confidence"],
        status=row["status"],
        freshness=row["freshness"],
        score=score,
        tags=tuple(tag for tag in row["tags"].split(",") if tag),
        matched_by=matched_by,
        safety_flags=tuple(flag for flag in row["safety_flags"].split(",") if flag),
        page_type=row["page_type"],
    )


def _filter_sql(filters: SearchFilters, *, table_alias: str = "") -> tuple[str, list[object]]:
    alias = f"{table_alias}." if table_alias else ""
    clauses: list[str] = []
    params: list[object] = []

    if filters.tags:
        tag_clauses = []
        for tag in filters.tags:
            tag_clauses.append(f"(',' || lower({alias}tags) || ',') LIKE ?")
            params.append(f"%,{_like_escape(tag.lower())},%")
        clauses.append(f"({' OR '.join(tag_clauses)})")
    if filters.source_types:
        clauses.append(f"lower({alias}source_type) IN ({_placeholders(filters.source_types)})")
        params.extend(value.lower() for value in filters.source_types)
    if filters.statuses:
        clauses.append(f"lower({alias}status) IN ({_placeholders(filters.statuses)})")
        params.extend(value.lower() for value in filters.statuses)
    if filters.freshness:
        clauses.append(f"lower({alias}freshness) IN ({_placeholders(filters.freshness)})")
        params.extend(value.lower() for value in filters.freshness)
    if filters.path_prefixes:
        prefix_clauses = []
        for prefix in filters.path_prefixes:
            prefix_clauses.append(f"{alias}relative_path LIKE ?")
            params.append(f"{_like_escape(prefix)}%")
        clauses.append(f"({' OR '.join(prefix_clauses)})")
    if filters.min_confidence:
        clauses.append(
            f"""
            (CASE lower({alias}confidence)
                WHEN 'low' THEN 1
                WHEN 'medium' THEN 2
                WHEN 'high' THEN 3
                ELSE 0
            END) >= ?
            """
        )
        params.append(CONFIDENCE_ORDER.get(filters.min_confidence.lower(), 0))

    if not clauses:
        return "", []
    return " AND " + " AND ".join(clauses), params


def _placeholders(values: Sequence[str]) -> str:
    return ", ".join("?" for _ in values)


def _like_escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
