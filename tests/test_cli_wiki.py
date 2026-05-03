"""当前文件作用：验证 Wiki CLI 的 validate、lint 和 research 写入边界。"""

from __future__ import annotations

import json
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path

from ai_local_knowledge_base.cli import main


class CliWikiTests(unittest.TestCase):
    def test_wiki_validate_reports_only_llm_wiki_pages(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            (root / "wiki" / "architecture").mkdir(parents=True)
            (root / "cards").mkdir(parents=True)
            (root / "wiki" / "architecture" / "llm-wiki.md").write_text(
                "\n".join(
                    [
                        "---",
                        "schema_version: llm-wiki-page-v1",
                        "title: LLM Wiki",
                        "page_type: architecture",
                        "status: candidate",
                        "confidence: medium",
                        "freshness: stable",
                        "source_type: synthesized",
                        "provenance: [docs/llm-wiki-knowledge-os.md]",
                        "updated_at: 2026-05-02",
                        "tags: [llm-wiki]",
                        "---",
                        "# LLM Wiki",
                    ]
                ),
                encoding="utf-8",
            )
            (root / "cards" / "card.md").write_text("# normal card\n", encoding="utf-8")

            with redirect_stdout(StringIO()) as stdout:
                exit_code = main(["wiki", "validate", "--knowledge-root", str(root)])

            payload = json.loads(stdout.getvalue())
            self.assertEqual(exit_code, 0)
            self.assertEqual(payload["wiki_page_count"], 1)
            self.assertEqual(payload["invalid_count"], 0)

    def test_wiki_lint_flags_candidate_used_as_approved(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            (root / "wiki" / "practice").mkdir(parents=True)
            (root / "wiki" / "practice" / "candidate.md").write_text(
                "\n".join(
                    [
                        "---",
                        "schema_version: llm-wiki-page-v1",
                        "title: Candidate As Approved",
                        "page_type: practice",
                        "status: candidate",
                        "confidence: high",
                        "freshness: stable",
                        "source_type: blog",
                        "provenance: [https://example.com/blog]",
                        "updated_at: 2026-05-02",
                        "tags: [rag]",
                        "---",
                        "# Candidate As Approved",
                        "",
                        "这个 candidate 可以作为 approved 强依据使用。",
                    ]
                ),
                encoding="utf-8",
            )

            with redirect_stdout(StringIO()) as stdout:
                exit_code = main(["wiki", "lint", "--knowledge-root", str(root)])

            payload = json.loads(stdout.getvalue())
            self.assertEqual(exit_code, 1)
            self.assertGreaterEqual(payload["finding_count"], 1)
            self.assertIn(
                "candidate_claims_approved",
                {finding["finding"] for finding in payload["findings"]},
            )

    def test_research_run_requires_confirmation_before_writing_candidate_pages(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            root.mkdir()

            with redirect_stdout(StringIO()) as stdout:
                exit_code = main(
                    [
                        "research",
                        "run",
                        "--knowledge-root",
                        str(root),
                        "--topic",
                        "LLM Wiki vs RAG vs GraphRAG",
                    ]
                )

            payload = json.loads(stdout.getvalue())
            self.assertEqual(exit_code, 0)
            self.assertEqual(payload["status"], "blocked")
            self.assertFalse((root / "wiki").exists())

    def test_research_run_writes_source_index_and_research_candidates_after_confirmation(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            root.mkdir()

            with redirect_stdout(StringIO()) as stdout:
                exit_code = main(
                    [
                        "research",
                        "run",
                        "--knowledge-root",
                        str(root),
                        "--topic",
                        "LLM Wiki vs RAG vs GraphRAG",
                        "--confirmed",
                    ]
                )

            payload = json.loads(stdout.getvalue())
            self.assertEqual(exit_code, 0)
            self.assertEqual(payload["status"], "generated")
            self.assertEqual(payload["page_count"], 2)
            for page in payload["pages"]:
                text = Path(page).read_text(encoding="utf-8")
                self.assertIn("schema_version: llm-wiki-page-v1", text)
                self.assertIn("status: candidate", text)
                self.assertNotIn("status: approved", text)

    def test_research_run_outputs_lint_clean_candidate_pages(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            root.mkdir()

            with redirect_stdout(StringIO()):
                main(
                    [
                        "research",
                        "run",
                        "--knowledge-root",
                        str(root),
                        "--topic",
                        "LLM Wiki vs RAG vs GraphRAG",
                        "--confirmed",
                    ]
                )
            with redirect_stdout(StringIO()) as stdout:
                exit_code = main(["wiki", "lint", "--knowledge-root", str(root)])

            payload = json.loads(stdout.getvalue())
            self.assertEqual(exit_code, 0)
            self.assertEqual(payload["finding_count"], 0)


if __name__ == "__main__":
    unittest.main()
