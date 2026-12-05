"""当前文件作用：验证只读知识卡片检索和路径边界。"""

from __future__ import annotations

import sqlite3
import json
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from ai_local_knowledge_base.retrieval.search import read_card, search_kb
from ai_local_knowledge_base.storage.manifest import build_manifest_records, save_manifest_records, scan_markdown_files
from ai_local_knowledge_base.storage.sqlite_index import SqliteSearchResult
from ai_local_knowledge_base.storage.sqlite_index import rebuild_sqlite_index


class RetrievalTests(unittest.TestCase):
    def test_search_kb_returns_source_metadata_and_excerpt(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            (root / "cards" / "rag").mkdir(parents=True)
            (root / "cards" / "rag" / "fts-search.md").write_text(
                "\n".join(
                    [
                        "---",
                        "title: FTS Search",
                        "tags: [rag, mcp]",
                        "source: https://example.com/fts-search",
                        "updated_at: 2026-04-30",
                        "confidence: high",
                        "---",
                        "# FTS Search",
                        "BM25, metadata filter, and rerank work together for MCP local RAG.",
                    ]
                ),
                encoding="utf-8",
            )

            results = search_kb(root, "BM25 metadata MCP", top_k=3)

            self.assertEqual(len(results), 1)
            self.assertEqual(results[0].relative_path, "cards/rag/fts-search.md")
            self.assertEqual(results[0].title, "FTS Search")
            self.assertEqual(results[0].source, "https://example.com/fts-search")
            self.assertEqual(results[0].source_url, "https://example.com/fts-search")
            self.assertEqual(results[0].updated_at, "2026-04-30")
            self.assertEqual(results[0].confidence, "high")
            self.assertIn("BM25", results[0].excerpt)
            self.assertEqual(results[0].matched_by, "markdown_scan")
            self.assertEqual(results[0].index_status, "missing")

    def test_search_kb_uses_sqlite_index_when_fresh_index_exists(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            (root / "cards").mkdir(parents=True)
            card = root / "cards" / "indexed.md"
            card.write_text(
                "\n".join(
                    [
                        "---",
                        "title: Indexed Search",
                        "source_url: https://example.com/indexed",
                        "updated_at: 2026-04-30",
                        "confidence: high",
                        "---",
                        "# Indexed Search",
                        "sqlitefts proves this result came from the derived index.",
                    ]
                ),
                encoding="utf-8",
            )
            files = scan_markdown_files(root)
            records = build_manifest_records(
                files,
                root,
                chunker_version="markdown-aware-v1",
            )
            save_manifest_records(records, root / "index" / "manifests" / "manifest.json")
            rebuild_sqlite_index(root, root / "index" / "sqlite" / "kb.sqlite3")
            _write_legacy_vector_index(root, "cards/indexed.md", {"sqlitefts": 1})

            results = search_kb(root, "sqlitefts", top_k=3)

            self.assertEqual(results[0].relative_path, "cards/indexed.md")
            self.assertEqual(results[0].matched_by, "sqlite_fts")
            self.assertEqual(results[0].retrieval_channels, ("sqlite_fts",))
            self.assertEqual(results[0].index_status, "fresh")
            self.assertEqual(results[0].source_url, "https://example.com/indexed")

    def test_search_kb_marks_stale_index_and_falls_back_to_markdown_scan(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            (root / "cards").mkdir(parents=True)
            card = root / "cards" / "stale.md"
            card.write_text("# Old\noldtoken\n", encoding="utf-8")
            files = scan_markdown_files(root)
            records = build_manifest_records(
                files,
                root,
                chunker_version="markdown-aware-v1",
            )
            save_manifest_records(records, root / "index" / "manifests" / "manifest.json")
            rebuild_sqlite_index(root, root / "index" / "sqlite" / "kb.sqlite3")
            card.write_text("# New\nnewtoken\n", encoding="utf-8")

            results = search_kb(root, "newtoken", top_k=3)

            self.assertEqual(results[0].relative_path, "cards/stale.md")
            self.assertEqual(results[0].matched_by, "markdown_scan")
            self.assertEqual(results[0].index_status, "stale")

    def test_search_kb_marks_schema_refresh_required_and_uses_markdown_source(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            (root / "cards").mkdir(parents=True)
            card = root / "cards" / "schema.md"
            card.write_text("# Schema Refresh\nschemafreshness\n", encoding="utf-8")
            files = scan_markdown_files(root)
            records = build_manifest_records(
                files,
                root,
                chunker_version="markdown-aware-v1",
            )
            save_manifest_records(records, root / "index" / "manifests" / "manifest.json")
            db_path = root / "index" / "sqlite" / "kb.sqlite3"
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
                conn.commit()

            results = search_kb(root, "schemafreshness", top_k=3)

            self.assertEqual(results[0].relative_path, "cards/schema.md")
            self.assertEqual(results[0].matched_by, "markdown_scan")
            self.assertEqual(results[0].index_status, "schema_refresh_required")

    def test_search_kb_expands_ai_app_development_terms(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            (root / "cards" / "llm-api").mkdir(parents=True)
            (root / "cards" / "llm-api" / "streaming.md").write_text(
                "# Streaming Response\n\nUse SSE and server-sent events for token streaming responses.",
                encoding="utf-8",
            )
            (root / "cards" / "evaluation-observability").mkdir(parents=True)
            (root / "cards" / "evaluation-observability" / "tracing.md").write_text(
                "# Observability\n\nLangSmith tracing helps evaluate LLM application workflows.",
                encoding="utf-8",
            )

            streaming_results = search_kb(root, "流式输出怎么做", top_k=1)
            observability_results = search_kb(root, "可观测性怎么做", top_k=1)

            self.assertEqual(streaming_results[0].relative_path, "cards/llm-api/streaming.md")
            self.assertEqual(
                observability_results[0].relative_path,
                "cards/evaluation-observability/tracing.md",
            )

    def test_search_kb_prefers_newer_knowledge_when_relevance_is_close(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            (root / "cards").mkdir(parents=True)
            (root / "cards" / "a-old-context.md").write_text(
                "\n".join(
                    [
                        "---",
                        "title: Context Pack",
                        "updated_at: 2026-05-01",
                        "status: candidate",
                        "---",
                        "# Context Pack",
                        "Codex candidate context retrieval MCP resource evidence.",
                    ]
                ),
                encoding="utf-8",
            )
            (root / "cards" / "z-new-context.md").write_text(
                "\n".join(
                    [
                        "---",
                        "title: Context Pack",
                        "updated_at: 2026-05-20",
                        "status: candidate",
                        "---",
                        "# Context Pack",
                        "Codex candidate context retrieval MCP resource evidence.",
                    ]
                ),
                encoding="utf-8",
            )

            results = search_kb(root, "Codex candidate context retrieval", top_k=2)

            self.assertEqual(results[0].relative_path, "cards/z-new-context.md")

    def test_search_kb_recency_accepts_windows_style_updated_at(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            (root / "cards").mkdir(parents=True)
            (root / "cards" / "a-old-context.md").write_text(
                "\n".join(
                    [
                        "---",
                        "title: Context Pack",
                        "updated_at: 2026/5/1 10:00:13",
                        "status: candidate",
                        "---",
                        "# Context Pack",
                        "Codex candidate context retrieval MCP resource evidence.",
                    ]
                ),
                encoding="utf-8",
            )
            (root / "cards" / "z-new-context.md").write_text(
                "\n".join(
                    [
                        "---",
                        "title: Context Pack",
                        "updated_at: 2026/5/20 10:02:49",
                        "status: candidate",
                        "---",
                        "# Context Pack",
                        "Codex candidate context retrieval MCP resource evidence.",
                    ]
                ),
                encoding="utf-8",
            )

            results = search_kb(root, "Codex candidate context retrieval", top_k=2)

            self.assertEqual(results[0].relative_path, "cards/z-new-context.md")

    def test_search_kb_keeps_governance_docs_above_candidate_noise(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            root.mkdir()
            (root / "ai-local-knowledge-base-final-plan.md").write_text(
                "# 最终形态方案\n\n检索质量评估应该覆盖 Top-K、MRR、来源完整、敏感泄露、答案要点覆盖等指标。",
                encoding="utf-8",
            )
            (root / "cards" / "ai-app-observability-evaluation-langsmith").mkdir(parents=True)
            for index in range(24):
                (root / "cards" / "ai-app-observability-evaluation-langsmith" / f"candidate-{index}.md").write_text(
                    "\n".join(
                        [
                            "---",
                            f"title: Candidate {index}",
                            "tags: [ai, app, observability, evaluation, langsmith]",
                            "source_type: github",
                            "confidence: medium",
                            "status: candidate",
                            "freshness: check-before-implementation",
                            "---",
                            f"# Candidate {index}",
                            "AI app observability evaluation langsmith evaluation metrics benchmark answer quality trace.",
                        ]
                    ),
                    encoding="utf-8",
                )
            files = scan_markdown_files(root)
            records = build_manifest_records(
                files,
                root,
                chunker_version="markdown-aware-v1",
            )
            save_manifest_records(records, root / "index" / "manifests" / "manifest.json")
            rebuild_sqlite_index(root, root / "index" / "sqlite" / "kb.sqlite3")

            results = search_kb(root, "检索质量评估应该覆盖哪些指标？", top_k=5)

            self.assertEqual(results[0].relative_path, "ai-local-knowledge-base-final-plan.md")

    def test_search_kb_uses_query_type_to_prefer_wiki_architecture_pages(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            (root / "wiki" / "architecture").mkdir(parents=True)
            (root / "cards" / "rag").mkdir(parents=True)
            (root / "wiki" / "architecture" / "llm-wiki.md").write_text(
                "\n".join(
                    [
                        "---",
                        "schema_version: llm-wiki-page-v1",
                        "title: LLM Wiki Architecture",
                        "page_type: architecture",
                        "status: approved",
                        "confidence: high",
                        "freshness: stable",
                        "source_type: project",
                        "provenance: [docs/llm-wiki-knowledge-os.md]",
                        "updated_at: 2026-05-02",
                        "tags: [llm-wiki, rag]",
                        "---",
                        "# LLM Wiki Architecture",
                        "RAG GraphRAG LLM Wiki architecture knowledge operating system.",
                    ]
                ),
                encoding="utf-8",
            )
            (root / "cards" / "rag" / "candidate-rag.md").write_text(
                "\n".join(
                    [
                        "---",
                        "title: RAG Candidate",
                        "tags: [rag]",
                        "status: candidate",
                        "confidence: medium",
                        "freshness: check-before-implementation",
                        "source_type: blog",
                        "---",
                        "# RAG Candidate",
                        "RAG GraphRAG LLM Wiki architecture knowledge operating system architecture architecture.",
                    ]
                ),
                encoding="utf-8",
            )

            results = search_kb(root, "LLM Wiki RAG GraphRAG 架构", top_k=1, query_type="architecture")

            self.assertEqual(results[0].relative_path, "wiki/architecture/llm-wiki.md")

    def test_search_kb_overfetches_index_candidates_before_final_rerank(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            root.mkdir()
            (root / "ai-local-knowledge-base-final-plan.md").write_text(
                "# 最终形态方案\n\n检索质量评估应该覆盖 Top-K、MRR、来源完整、敏感泄露、答案要点覆盖等指标。",
                encoding="utf-8",
            )
            files = scan_markdown_files(root)
            records = build_manifest_records(
                files,
                root,
                chunker_version="markdown-aware-v1",
            )
            save_manifest_records(records, root / "index" / "manifests" / "manifest.json")
            rebuild_sqlite_index(root, root / "index" / "sqlite" / "kb.sqlite3")

            def fake_sqlite_search(*args: object, **kwargs: object) -> list[SqliteSearchResult]:
                requested_top_k = int(kwargs["top_k"])
                rows = [
                    SqliteSearchResult(
                        relative_path=f"cards/noise/candidate-{index:02d}.md",
                        title=f"Candidate {index:02d}",
                        excerpt="AI app observability evaluation langsmith.",
                        source=f"https://example.com/candidate-{index:02d}",
                        source_url=f"https://example.com/candidate-{index:02d}",
                        source_path=f"cards/noise/candidate-{index:02d}.md",
                        source_type="github",
                        updated_at="2026-04-30",
                        confidence="medium",
                        status="candidate",
                        freshness="check-before-implementation",
                        score=1.0,
                        tags=("ai", "evaluation", "langsmith"),
                        matched_by="sqlite_scan",
                        safety_flags=(),
                    )
                    for index in range(min(requested_top_k, 60))
                ]
                if requested_top_k >= 120:
                    rows.append(
                        SqliteSearchResult(
                            relative_path="ai-local-knowledge-base-final-plan.md",
                            title="最终形态方案",
                            excerpt="检索质量评估应该覆盖 Top-K、MRR、来源完整、敏感泄露、答案要点覆盖等指标。",
                            source="ai-local-knowledge-base-final-plan.md",
                            source_url="",
                            source_path="ai-local-knowledge-base-final-plan.md",
                            source_type="unknown",
                            updated_at="2026-04-30",
                            confidence="unknown",
                            status="unknown",
                            freshness="unknown",
                            score=30.0,
                            tags=(),
                            matched_by="sqlite_scan",
                            safety_flags=(),
                        )
                    )
                return rows[:requested_top_k]

            with patch("ai_local_knowledge_base.storage.sqlite_index.search_sqlite_index", fake_sqlite_search):
                results = search_kb(root, "检索质量评估应该覆盖哪些指标？", top_k=5)

            self.assertEqual(results[0].relative_path, "ai-local-knowledge-base-final-plan.md")

    def test_read_card_rejects_paths_outside_knowledge_root(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            root.mkdir()
            outside = Path(temp_dir) / "outside.md"
            outside.write_text("# outside\n", encoding="utf-8")

            with self.assertRaises(ValueError):
                read_card(root, "../outside.md")

    def test_read_card_rejects_sensitive_or_non_markdown_paths(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            root.mkdir()
            (root / ".env").write_text("TOKEN=real", encoding="utf-8")
            (root / "notes.txt").write_text("plain text", encoding="utf-8")

            with self.assertRaises(ValueError):
                read_card(root, ".env")
            with self.assertRaises(ValueError):
                read_card(root, "notes.txt")


def _write_legacy_vector_index(root: Path, relative_path: str, vector: dict[str, int]) -> None:
    index_path = root / "index" / "vector" / "vectors.json"
    index_path.parent.mkdir(parents=True, exist_ok=True)
    index_path.write_text(
        json.dumps(
            {
                "schema_version": "ai-local-kb-vector-v1",
                "embedding_provider": "local-token-v1",
                "requested_embedding_provider": "local-token-v1",
                "embedding_model": "local-token-v1",
                "embedding_dimension": 0,
                "embedding_api_base": "",
                "embedding_api_key_env": "",
                "vector_type": "term-frequency",
                "document_count": 1,
                "documents": [
                    {
                        "relative_path": relative_path,
                        "title": Path(relative_path).stem,
                        "vector": vector,
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )


if __name__ == "__main__":
    unittest.main()
