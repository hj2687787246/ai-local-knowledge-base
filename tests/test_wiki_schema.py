"""当前文件作用：验证 LLM Wiki 页面 schema、治理 lint 和写回安全。"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from ai_local_knowledge_base.storage.wiki_schema import lint_wiki_file, validate_wiki_file


class WikiSchemaTests(unittest.TestCase):
    def test_validate_wiki_file_accepts_approved_page_with_provenance(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            page_path = Path(temp_dir) / "architecture.md"
            page_path.write_text(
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
                        "provenance: [D:/Develop/Projects/ai-local-knowledge-base/docs/llm-wiki-knowledge-os.md]",
                        "updated_at: 2026-05-02",
                        "tags: [llm-wiki, architecture]",
                        "---",
                        "# LLM Wiki Architecture",
                        "",
                        "Raw / Wiki / Schema / Index / Runtime.",
                    ]
                ),
                encoding="utf-8",
            )

            result = validate_wiki_file(page_path)

            self.assertTrue(result.valid)
            self.assertEqual(result.errors, [])

    def test_validate_wiki_file_rejects_approved_page_without_provenance(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            page_path = Path(temp_dir) / "unsafe.md"
            page_path.write_text(
                "\n".join(
                    [
                        "---",
                        "schema_version: llm-wiki-page-v1",
                        "title: Unsafe Approved Page",
                        "page_type: practice",
                        "status: approved",
                        "confidence: high",
                        "freshness: stable",
                        "source_type: blog",
                        "updated_at: 2026-05-02",
                        "tags: [rag]",
                        "---",
                        "# Unsafe Approved Page",
                        "",
                        "只有模型生成的结论。",
                    ]
                ),
                encoding="utf-8",
            )

            result = validate_wiki_file(page_path)

            self.assertFalse(result.valid)
            self.assertIn("provenance", result.errors)
            self.assertIn("approved_provenance", result.errors)

    def test_lint_wiki_file_flags_high_confidence_course_as_weak_evidence(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            page_path = Path(temp_dir) / "course.md"
            page_path.write_text(
                "\n".join(
                    [
                        "---",
                        "schema_version: llm-wiki-page-v1",
                        "title: Course Index",
                        "page_type: source_index",
                        "status: approved",
                        "confidence: high",
                        "freshness: stable",
                        "source_type: course",
                        "provenance: [https://tgltommy.com/]",
                        "updated_at: 2026-05-02",
                        "tags: [rag]",
                        "---",
                        "# Course Index",
                        "",
                        "课程目录直接变成强结论。",
                    ]
                ),
                encoding="utf-8",
            )

            findings = lint_wiki_file(page_path)

            self.assertIn("high_confidence_weak_source", findings)


if __name__ == "__main__":
    unittest.main()
