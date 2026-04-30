"""当前文件作用：验证 MCP resources 和写入权限分级 payload。"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from ai_local_knowledge_base.mcp_server.server import (
    list_mcp_resources_payload,
    promote_daily_to_card_payload,
    read_knowledge_resource_payload,
    tool_permissions_payload,
)


class McpPermissionResourceTests(unittest.TestCase):
    def test_resource_payload_lists_and_reads_markdown_resource(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            (root / "cards").mkdir(parents=True)
            (root / "cards" / "boundary.md").write_text("# Boundary\nMCP resources are read-only context.\n", encoding="utf-8")

            listing = list_mcp_resources_payload(root, limit=5)
            resource = read_knowledge_resource_payload(root, listing["resources"][0]["uri"])

            self.assertEqual(listing["resources"][0]["uri"], "kb://card/cards%2Fboundary.md")
            self.assertEqual(resource["mime_type"], "text/markdown")
            self.assertIn("read-only context", resource["text"])

    def test_write_tool_requires_explicit_confirmation(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            root.mkdir()

            permissions = tool_permissions_payload()
            blocked = promote_daily_to_card_payload(root, "missing.json", topic="agent rag", confirmed=False)

            self.assertIn("promote_daily_to_card_tool", permissions["write_requires_confirmation"])
            self.assertEqual(blocked["status"], "blocked")
            self.assertTrue(blocked["requires_confirmation"])


if __name__ == "__main__":
    unittest.main()
