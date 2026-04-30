"""当前文件作用：验证只读知识卡片检索和路径边界。"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from ai_local_knowledge_base.retrieval.search import read_card, search_kb
from ai_local_knowledge_base.storage.manifest import build_manifest_records, save_manifest_records, scan_markdown_files
from ai_local_knowledge_base.storage.sqlite_index import rebuild_sqlite_index


class RetrievalTests(unittest.TestCase):
    def test_search_kb_returns_source_metadata_and_excerpt(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            (root / "cards" / "rag").mkdir(parents=True)
            (root / "cards" / "rag" / "hybrid-search.md").write_text(
                "\n".join(
                    [
                        "---",
                        "title: Hybrid Search",
                        "tags: [rag, mcp]",
                        "source: https://example.com/hybrid-search",
                        "updated_at: 2026-04-30",
                        "confidence: high",
                        "---",
                        "# Hybrid Search",
                        "BM25, vector search, and rerank work together for MCP local RAG.",
                    ]
                ),
                encoding="utf-8",
            )

            results = search_kb(root, "BM25 vector MCP", top_k=3)

            self.assertEqual(len(results), 1)
            self.assertEqual(results[0].relative_path, "cards/rag/hybrid-search.md")
            self.assertEqual(results[0].title, "Hybrid Search")
            self.assertEqual(results[0].source, "https://example.com/hybrid-search")
            self.assertEqual(results[0].source_url, "https://example.com/hybrid-search")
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
                embedding_model="local-token-v1",
            )
            save_manifest_records(records, root / "index" / "manifests" / "manifest.json")
            rebuild_sqlite_index(root, root / "index" / "sqlite" / "kb.sqlite3")

            results = search_kb(root, "sqlitefts", top_k=3)

            self.assertEqual(results[0].relative_path, "cards/indexed.md")
            self.assertEqual(results[0].matched_by, "sqlite_fts")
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
                embedding_model="local-token-v1",
            )
            save_manifest_records(records, root / "index" / "manifests" / "manifest.json")
            rebuild_sqlite_index(root, root / "index" / "sqlite" / "kb.sqlite3")
            card.write_text("# New\nnewtoken\n", encoding="utf-8")

            results = search_kb(root, "newtoken", top_k=3)

            self.assertEqual(results[0].relative_path, "cards/stale.md")
            self.assertEqual(results[0].matched_by, "markdown_scan")
            self.assertEqual(results[0].index_status, "stale")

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


if __name__ == "__main__":
    unittest.main()
