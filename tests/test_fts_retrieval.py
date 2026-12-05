"""当前文件作用：验证 FTS 主检索、metadata filter 和来源审计字段。"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ai_local_knowledge_base.retrieval.search import SearchFilters, search_kb
from ai_local_knowledge_base.storage.manifest import build_manifest_records, save_manifest_records, scan_markdown_files
from ai_local_knowledge_base.storage.sqlite_index import SqliteSearchResult
from ai_local_knowledge_base.storage.sqlite_index import rebuild_sqlite_index


class FtsRetrievalTests(unittest.TestCase):
    def test_search_kb_expands_chinese_knowledge_base_query_to_rag_terms(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            (root / "cards" / "rag").mkdir(parents=True)
            (root / "cards" / "rag" / "english-rag.md").write_text(
                "\n".join(
                    [
                        "---",
                        "title: Production RAG",
                        "status: approved",
                        "tags: [rag, retrieval-augmented-generation]",
                        "source_type: official",
                        "source_url: https://example.com/rag",
                        "updated_at: 2026-04-30",
                        "confidence: high",
                        "freshness: current",
                        "---",
                        "# Production RAG",
                        "Retrieval augmented generation connects private documents with LLM answers.",
                    ]
                ),
                encoding="utf-8",
            )

            results = search_kb(root, "知识库", top_k=3)

            self.assertEqual(results[0].relative_path, "cards/rag/english-rag.md")

    def test_search_kb_expands_english_agent_query_to_chinese_terms(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            (root / "cards" / "agent").mkdir(parents=True)
            (root / "cards" / "agent" / "chinese-agent.md").write_text(
                "\n".join(
                    [
                        "---",
                        "title: 智能体工具调用",
                        "status: approved",
                        "tags: [智能体, 工具调用]",
                        "source_type: official",
                        "source_url: https://example.com/workflow",
                        "updated_at: 2026-04-30",
                        "confidence: high",
                        "freshness: current",
                        "---",
                        "# 智能体工具调用",
                        "智能体通过工具调用和 ReAct 推理循环完成多步骤任务。",
                    ]
                ),
                encoding="utf-8",
            )

            results = search_kb(root, "agent tool calling", top_k=3)

            self.assertTrue(results)
            self.assertEqual(results[0].relative_path, "cards/agent/chinese-agent.md")

    def test_search_kb_uses_sqlite_fts_metadata_and_rerank(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            (root / "cards" / "rag").mkdir(parents=True)
            (root / "cards" / "rag" / "fts.md").write_text(
                "\n".join(
                    [
                        "---",
                        "schema_version: ai-local-kb-card-v1",
                        "title: FTS Retrieval",
                        "status: approved",
                        "tags: [rag, mcp]",
                        "source_type: official",
                        "source_url: https://example.com/fts",
                        "updated_at: 2026-04-30",
                        "confidence: high",
                        "freshness: current",
                        "---",
                        "# FTS Retrieval",
                        "BM25, metadata filter, and rerank build a stable MCP knowledge search chain.",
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

            results = search_kb(root, "BM25 metadata rerank MCP", top_k=3)

            self.assertEqual(results[0].relative_path, "cards/rag/fts.md")
            self.assertEqual(results[0].retrieval_channels, ("sqlite_fts",))
            self.assertEqual(results[0].matched_by, "sqlite_fts")
            self.assertEqual(results[0].index_status, "fresh")
            self.assertEqual(results[0].source_type, "official")
            self.assertEqual(results[0].status, "approved")
            self.assertEqual(results[0].freshness, "current")
            self.assertGreater(results[0].rerank_score, results[0].score)

    def test_search_kb_ignores_legacy_vector_index_when_sqlite_is_fresh(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            (root / "cards").mkdir(parents=True)
            (root / "cards" / "lexical-only.md").write_text(
                "\n".join(
                    [
                        "---",
                        "title: Lexical Only",
                        "status: approved",
                        "source_type: official",
                        "source_url: https://example.com/lexical",
                        "updated_at: 2026-04-30",
                        "confidence: high",
                        "freshness: current",
                        "---",
                        "# Lexical Only",
                        "alpha alpha alpha alpha alpha alpha alpha alpha alpha alpha",
                    ]
                ),
                encoding="utf-8",
            )
            (root / "cards" / "multi-channel.md").write_text(
                "\n".join(
                    [
                        "---",
                        "title: Multi Channel",
                        "status: approved",
                        "source_type: official",
                        "source_url: https://example.com/multi",
                        "updated_at: 2026-04-30",
                        "confidence: high",
                        "freshness: current",
                        "---",
                        "# Multi Channel",
                        "alpha",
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
            _write_legacy_vector_index(root, "cards/multi-channel.md", {"alpha": 1})

            def fake_sqlite_search(*args: object, **kwargs: object) -> list[SqliteSearchResult]:
                return [
                    SqliteSearchResult(
                        relative_path="cards/lexical-only.md",
                        title="Lexical Only",
                        excerpt="alpha alpha alpha",
                        source="https://example.com/lexical",
                        source_url="https://example.com/lexical",
                        source_path="cards/lexical-only.md",
                        source_type="official",
                        updated_at="2026-04-30",
                        confidence="high",
                        status="approved",
                        freshness="current",
                        score=100.0,
                        tags=(),
                        matched_by="sqlite_fts",
                        safety_flags=(),
                    ),
                    SqliteSearchResult(
                        relative_path="cards/multi-channel.md",
                        title="Multi Channel",
                        excerpt="alpha",
                        source="https://example.com/multi",
                        source_url="https://example.com/multi",
                        source_path="cards/multi-channel.md",
                        source_type="official",
                        updated_at="2026-04-30",
                        confidence="high",
                        status="approved",
                        freshness="current",
                        score=1.0,
                        tags=(),
                        matched_by="sqlite_fts",
                        safety_flags=(),
                    ),
                ]

            with patch("ai_local_knowledge_base.storage.sqlite_index.search_sqlite_index", fake_sqlite_search):
                results = search_kb(root, "alpha", top_k=2)

            self.assertEqual(results[0].relative_path, "cards/lexical-only.md")
            self.assertEqual(results[0].matched_by, "sqlite_fts")
            self.assertEqual(results[0].retrieval_channels, ("sqlite_fts",))
            self.assertEqual(results[1].retrieval_channels, ("sqlite_fts",))

    def test_search_kb_favors_daily_report_for_daily_query(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            (root / "daily" / "agent-rag").mkdir(parents=True)
            (root / "cards" / "agent-rag").mkdir(parents=True)
            (root / "daily" / "agent-rag" / "2026-04-30.md").write_text(
                "# agent rag 技术日报\n\nsources JSON 保存 popularity_score 和 failed_sources。\n",
                encoding="utf-8",
            )
            (root / "cards" / "agent-rag" / "candidate.md").write_text(
                "# Candidate\n\nagent rag sources JSON 保存候选素材。\n",
                encoding="utf-8",
            )

            results = search_kb(root, "agent rag 技术日报 sources JSON 保存了什么", top_k=2)

            self.assertEqual(results[0].relative_path, "daily/agent-rag/2026-04-30.md")

    def test_search_kb_favors_exact_daily_topic_slug_for_topic_query(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            (root / "daily" / "agent-rag").mkdir(parents=True)
            (root / "daily" / "agent-tool-calling-workflow-memory").mkdir(parents=True)
            (root / "daily" / "rag-evaluation-fts-retrieval-rerank").mkdir(parents=True)
            (root / "daily" / "agent-rag" / "2026-04-30.md").write_text(
                "# agent rag 技术日报\n\nGitHub HN arxiv 来源失败时单源失败不阻断。\n",
                encoding="utf-8",
            )
            (root / "daily" / "agent-tool-calling-workflow-memory" / "2026-04-30.md").write_text(
                "# agent workflow 技术日报\n\nagent GitHub HN arxiv 来源失败 日报 " * 4,
                encoding="utf-8",
            )
            (root / "daily" / "rag-evaluation-fts-retrieval-rerank" / "2026-04-30.md").write_text(
                "# rag evaluation 技术日报\n\nrag GitHub HN arxiv 来源失败 日报 " * 4,
                encoding="utf-8",
            )

            results = search_kb(root, "agent rag 日报里 GitHub HN arxiv 来源失败如何处理？", top_k=3)

            self.assertEqual(results[0].relative_path, "daily/agent-rag/2026-04-30.md")

    def test_search_kb_favors_template_for_knowledge_card_template_query(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            (root / "templates").mkdir(parents=True)
            (root / "cards" / "agent-rag").mkdir(parents=True)
            (root / "templates" / "knowledge-card-template.md").write_text(
                "# <知识卡片标题>\n\n## 编码前检查\n\nsource_type applies_to candidate\n",
                encoding="utf-8",
            )
            (root / "cards" / "agent-rag" / "candidate.md").write_text(
                "# Candidate\n\n知识卡片 status candidate 编码前检查。\n",
                encoding="utf-8",
            )

            results = search_kb(root, "候选知识卡片 status candidate 编码前应该怎么使用", top_k=2)

            self.assertEqual(results[0].relative_path, "templates/knowledge-card-template.md")

    def test_search_kb_favors_exact_entity_candidate_over_governance_noise(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            root.mkdir()
            (root / "cards" / "agent-rag").mkdir(parents=True)
            (root / "cards" / "ai-agent-steering-engineering").mkdir(parents=True)
            (root / "ai-local-knowledge-base-final-plan.md").write_text(
                "# Final Plan\n\nagent rag 候选卡片 来源 评估 规则 复用 最终形态 " * 6,
                encoding="utf-8",
            )
            (root / "cards" / "agent-rag" / "candidate-langgenius-dify.md").write_text(
                "\n".join(
                    [
                        "---",
                        "title: langgenius/dify",
                        "tags: [agent, rag, dify]",
                        "source_type: github",
                        "source_url: https://github.com/langgenius/dify",
                        "updated_at: 2026-04-30",
                        "confidence: medium",
                        "freshness: check-before-implementation",
                        "status: candidate",
                        "---",
                        "# langgenius/dify",
                        "Production-ready platform for agentic workflow development.",
                    ]
                ),
                encoding="utf-8",
            )
            for index in range(16):
                (root / "cards" / "ai-agent-steering-engineering" / f"governance-{index:02d}.md").write_text(
                    "\n".join(
                        [
                            "---",
                            f"title: Agent RAG Governance {index:02d}",
                            "tags: [agent, rag, governance]",
                            "source_type: project",
                            "updated_at: 2026-04-30",
                            "confidence: high",
                            "freshness: stable",
                            "status: approved",
                            "---",
                            f"# Agent RAG Governance {index:02d}",
                            "agent rag 候选卡片 来源 规则 复用 评估 编码前 知识库 " * 5,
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

            results = search_kb(root, "langgenius dify agent rag 候选卡片来源是什么？", top_k=5)

            self.assertIn(
                "cards/agent-rag/candidate-langgenius-dify.md",
                [result.relative_path for result in results],
            )

    def test_search_kb_applies_metadata_filters_before_rerank(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            (root / "cards").mkdir(parents=True)
            (root / "cards" / "official.md").write_text(
                "\n".join(
                    [
                        "---",
                        "title: Official MCP Resource",
                        "tags: [mcp, resource]",
                        "source_type: official",
                        "source_url: https://example.com/official",
                        "updated_at: 2026-04-30",
                        "confidence: high",
                        "freshness: current",
                        "---",
                        "# Official MCP Resource",
                        "MCP resources expose read-only knowledge context.",
                    ]
                ),
                encoding="utf-8",
            )
            (root / "cards" / "blog.md").write_text(
                "\n".join(
                    [
                        "---",
                        "title: Blog MCP Resource",
                        "tags: [mcp, resource]",
                        "source_type: blog",
                        "source_url: https://example.com/blog",
                        "updated_at: 2026-04-30",
                        "confidence: low",
                        "freshness: current",
                        "---",
                        "# Blog MCP Resource",
                        "MCP resources expose read-only knowledge context.",
                    ]
                ),
                encoding="utf-8",
            )

            results = search_kb(
                root,
                "MCP resources",
                top_k=5,
                filters=SearchFilters(tags=("resource",), source_types=("official",), min_confidence="medium"),
            )

            self.assertEqual([result.relative_path for result in results], ["cards/official.md"])

    def test_search_kb_indexed_metadata_filter_does_not_drop_late_matching_candidates(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            cards_dir = root / "cards"
            cards_dir.mkdir(parents=True)
            blog_body = " ".join(["mcp metadata filter candidate saturation"] * 8)
            official_body = "mcp metadata filter candidate saturation appears in the official source."
            for index in range(12):
                (cards_dir / f"blog-{index:02d}.md").write_text(
                    "\n".join(
                        [
                            "---",
                            f"title: Blog Candidate {index:02d}",
                            "tags: [mcp, filter]",
                            "source_type: blog",
                            "source_url: https://example.com/blog",
                            "updated_at: 2026-04-30",
                            "confidence: low",
                            "freshness: current",
                            "---",
                            f"# Blog Candidate {index:02d}",
                            blog_body,
                        ]
                    ),
                    encoding="utf-8",
                )
            (cards_dir / "zz-official.md").write_text(
                "\n".join(
                    [
                        "---",
                        "title: Official Candidate",
                        "tags: [mcp, filter]",
                        "source_type: official",
                        "source_url: https://example.com/official",
                        "updated_at: 2026-04-30",
                        "confidence: high",
                        "freshness: current",
                        "---",
                        "# Official Candidate",
                        official_body,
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

            results = search_kb(
                root,
                "mcp metadata filter candidate saturation",
                top_k=1,
                filters=SearchFilters(source_types=("official",), min_confidence="medium"),
            )

            self.assertEqual([result.relative_path for result in results], ["cards/zz-official.md"])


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
