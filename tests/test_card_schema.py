"""当前文件作用：验证知识卡片 schema、版本、来源、可信度和适用范围。"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from ai_local_knowledge_base.storage.card_schema import validate_card_file


class CardSchemaTests(unittest.TestCase):
    def test_validate_card_file_accepts_complete_card_metadata(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            card_path = Path(temp_dir) / "card.md"
            card_path.write_text(
                "\n".join(
                    [
                        "---",
                        "schema_version: ai-local-kb-card-v1",
                        "title: MCP Tool Permission Boundary",
                        "status: approved",
                        "tags: [mcp, security]",
                        "source_type: official",
                        "source_url: https://modelcontextprotocol.io",
                        "updated_at: 2026-04-30",
                        "confidence: high",
                        "freshness: check-before-implementation",
                        "applies_to: mcp>=1.0",
                        "---",
                        "# MCP Tool Permission Boundary",
                        "写入工具必须用户确认。",
                    ]
                ),
                encoding="utf-8",
            )

            result = validate_card_file(card_path)

            self.assertTrue(result.valid)
            self.assertEqual(result.schema_version, "ai-local-kb-card-v1")
            self.assertEqual(result.errors, [])

    def test_validate_card_file_rejects_missing_source_or_update_time(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            card_path = Path(temp_dir) / "card.md"
            card_path.write_text(
                "\n".join(
                    [
                        "---",
                        "title: Missing Audit Fields",
                        "tags: [mcp]",
                        "confidence: high",
                        "---",
                        "# Missing Audit Fields",
                    ]
                ),
                encoding="utf-8",
            )

            result = validate_card_file(card_path)

            self.assertFalse(result.valid)
            self.assertIn("schema_version", result.errors)
            self.assertIn("source_url/source", result.errors)
            self.assertIn("updated_at", result.errors)


if __name__ == "__main__":
    unittest.main()
