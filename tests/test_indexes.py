"""当前文件作用：验证 SQLite 全文索引和轻量向量派生索引可从 Markdown 重建。"""

from __future__ import annotations

import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from ai_local_knowledge_base.storage.sqlite_index import (
    SQLITE_INDEX_SCHEMA_VERSION,
    rebuild_sqlite_index,
    search_sqlite_index,
    sqlite_index_schema_status,
)
from ai_local_knowledge_base.storage.vector_index import rebuild_vector_index, search_vector_index


class IndexTests(unittest.TestCase):
    def test_rebuild_sqlite_index_and_search(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            db_path = Path(temp_dir) / "index" / "kb.sqlite3"
            (root / "cards").mkdir(parents=True)
            (root / "cards" / "hybrid-search.md").write_text(
                "\n".join(
                    [
                        "---",
                        "title: Hybrid Search",
                        "source: https://example.com/hybrid",
                        "updated_at: 2026-04-30",
                        "confidence: high",
                        "---",
                        "# Hybrid Search",
                        "BM25 and vector search improve local knowledge retrieval.",
                    ]
                ),
                encoding="utf-8",
            )

            stats = rebuild_sqlite_index(root, db_path)
            results = search_sqlite_index(db_path, "BM25 vector", top_k=3)

            self.assertEqual(stats["document_count"], 1)
            self.assertEqual(sqlite_index_schema_status(db_path), "current")
            with closing(sqlite3.connect(db_path)) as conn:
                row = conn.execute(
                    "SELECT value FROM index_metadata WHERE key = 'schema_version'"
                ).fetchone()
            self.assertEqual(row[0], SQLITE_INDEX_SCHEMA_VERSION)
            self.assertEqual(results[0].relative_path, "cards/hybrid-search.md")
            self.assertEqual(results[0].source, "https://example.com/hybrid")

    def test_sqlite_search_falls_back_to_index_scan_when_fts_has_no_cjk_hit(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            db_path = Path(temp_dir) / "index" / "kb.sqlite3"
            (root / "cards").mkdir(parents=True)
            (root / "cards" / "api-freshness.md").write_text(
                "\n".join(
                    [
                        "---",
                        "title: 高变化 API 新鲜度",
                        "source: https://example.com/api",
                        "updated_at: 2026-04-30",
                        "confidence: high",
                        "---",
                        "# 高变化 API 新鲜度",
                        "写高变化 API 代码前要二次确认官方最新文档，不能只依赖既有卡片。",
                    ]
                ),
                encoding="utf-8",
            )

            rebuild_sqlite_index(root, db_path)
            results = search_sqlite_index(db_path, "写高变化 API 代码前要怎么确认最新用法？", top_k=3)

            self.assertTrue(results)
            self.assertEqual(results[0].relative_path, "cards/api-freshness.md")
            self.assertEqual(results[0].matched_by, "sqlite_scan")

    def test_sqlite_index_uses_file_date_when_updated_at_is_missing(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            db_path = Path(temp_dir) / "index" / "kb.sqlite3"
            (root / "cards").mkdir(parents=True)
            (root / "cards" / "boundary.md").write_text(
                "# Boundary\nKnowledge base supplies context to commander workflows.\n",
                encoding="utf-8",
            )

            rebuild_sqlite_index(root, db_path)
            results = search_sqlite_index(db_path, "commander context", top_k=3)

            self.assertTrue(results)
            self.assertRegex(results[0].updated_at, r"^\d{4}-\d{2}-\d{2}$")

    def test_sqlite_search_quotes_fts_tokens_with_punctuation(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            db_path = Path(temp_dir) / "index" / "kb.sqlite3"
            (root / "cards").mkdir(parents=True)
            (root / "cards" / "freshness.md").write_text(
                "# Freshness\ncheck-before-implementation prevents stale API usage.\n",
                encoding="utf-8",
            )

            rebuild_sqlite_index(root, db_path)
            results = search_sqlite_index(db_path, "check-before-implementation API", top_k=3)

            self.assertTrue(results)
            self.assertEqual(results[0].relative_path, "cards/freshness.md")

    def test_sqlite_search_requires_current_schema(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            db_path = Path(temp_dir) / "index" / "kb.sqlite3"
            db_path.parent.mkdir(parents=True)
            with closing(sqlite3.connect(db_path)) as conn:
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
                        tags TEXT NOT NULL,
                        safety_flags TEXT NOT NULL,
                        sha256 TEXT NOT NULL
                    )
                    """
                )
                conn.execute(
                    """
                    INSERT INTO documents
                    (relative_path, title, body, source, source_url, source_path, source_type, updated_at, confidence, status, freshness, tags, safety_flags, sha256)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        "cards/existing-index.md",
                        "Existing Index",
                        "existing sqlite index should remain searchable",
                        "",
                        "",
                        "",
                        "project",
                        "2026-05-02",
                        "medium",
                        "approved",
                        "stable",
                        "sqlite",
                        "",
                        "abc",
                    ),
                )
                conn.commit()

            self.assertEqual(sqlite_index_schema_status(db_path), "schema_refresh_required")

            with self.assertRaises(ValueError):
                search_sqlite_index(db_path, "existing sqlite", top_k=3)

    def test_rebuild_vector_index_and_search(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            index_path = Path(temp_dir) / "index" / "vectors.json"
            (root / "cards").mkdir(parents=True)
            (root / "cards" / "agent-rag.md").write_text(
                "# Agent RAG\nAgentic retrieval combines planning and grounded knowledge.\n",
                encoding="utf-8",
            )
            (root / "cards" / "docker.md").write_text(
                "# Docker\nContainer runtime notes.\n",
                encoding="utf-8",
            )

            stats = rebuild_vector_index(root, index_path, embedding_model="local-token-v1")
            results = search_vector_index(index_path, "agent retrieval", top_k=2)

            self.assertEqual(stats["document_count"], 2)
            self.assertEqual(results[0].relative_path, "cards/agent-rag.md")
            self.assertGreater(results[0].score, 0)


if __name__ == "__main__":
    unittest.main()
