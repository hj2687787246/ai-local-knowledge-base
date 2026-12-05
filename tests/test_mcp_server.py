"""当前文件作用：验证 MCP 适配层返回稳定的只读工具 payload。"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from ai_local_knowledge_base.mcp_server.server import (
    create_mcp_server,
    find_related_projects_payload,
    latest_daily_payload,
    read_card_payload,
    search_kb_payload,
)


class McpServerPayloadTests(unittest.TestCase):
    def test_search_kb_payload_returns_structured_results(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            (root / "cards").mkdir(parents=True)
            (root / "cards" / "mcp-local-rag.md").write_text(
                "\n".join(
                    [
                        "---",
                        "title: MCP Local RAG",
                        "source_url: https://example.com/mcp-local-rag",
                        "updated_at: 2026-04-30",
                        "confidence: medium",
                        "---",
                        "# MCP Local RAG",
                        "Expose Markdown knowledge through read-only MCP tools.",
                    ]
                ),
                encoding="utf-8",
            )

            payload = search_kb_payload(root, "Markdown MCP", top_k=5)

            self.assertEqual(payload["query"], "Markdown MCP")
            self.assertEqual(payload["count"], 1)
            self.assertEqual(payload["results"][0]["relative_path"], "cards/mcp-local-rag.md")
            self.assertEqual(payload["results"][0]["updated_at"], "2026-04-30")
            self.assertEqual(payload["results"][0]["source_url"], "https://example.com/mcp-local-rag")
            self.assertIn("matched_by", payload["results"][0])
            self.assertIn("index_status", payload["results"][0])

    def test_search_kb_payload_returns_supporting_context_beyond_top_results(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            (root / "cards").mkdir(parents=True)
            for index in range(5):
                (root / "cards" / f"mcp-context-{index}.md").write_text(
                    "\n".join(
                        [
                            "---",
                            f"title: MCP Context {index}",
                            "source_type: github",
                            "status: candidate",
                            "---",
                            f"# MCP Context {index}",
                            "MCP resource context pack evidence for Codex.",
                        ]
                    ),
                    encoding="utf-8",
                )

            payload = search_kb_payload(root, "MCP resource context", top_k=2, context_k=5)

            self.assertEqual(payload["count"], 2)
            self.assertEqual(payload["context_count"], 5)
            self.assertEqual(len(payload["results"]), 2)
            self.assertEqual(len(payload["supporting_results"]), 3)
            self.assertNotIn(payload["results"][0], payload["supporting_results"])

    def test_read_card_payload_returns_content_and_path(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            (root / "cards").mkdir(parents=True)
            (root / "cards" / "tool-boundary.md").write_text("# Tool Boundary\n", encoding="utf-8")

            payload = read_card_payload(root, "cards/tool-boundary.md")

            self.assertEqual(payload["relative_path"], "cards/tool-boundary.md")
            self.assertIn("# Tool Boundary", payload["content"])

    def test_create_mcp_server_registers_without_error(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            root.mkdir()

            server = create_mcp_server(root)

            self.assertIsNotNone(server)

    def test_latest_daily_payload_and_related_projects_payload(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            (root / "daily" / "agent-rag").mkdir(parents=True)
            (root / "examples").mkdir(parents=True)
            (root / "daily" / "agent-rag" / "2026-04-30.md").write_text("# Daily\n", encoding="utf-8")
            (root / "examples" / "agent-rag.md").write_text("# Agent RAG\nlocal RAG project\n", encoding="utf-8")

            daily = latest_daily_payload(root, "agent rag", days=1)
            projects = find_related_projects_payload(root, "local RAG", top_k=1)

            self.assertEqual(daily["reports"][0]["relative_path"], "daily/agent-rag/2026-04-30.md")
            self.assertEqual(daily["count"], 1)
            self.assertEqual(projects["results"][0]["relative_path"], "examples/agent-rag.md")

    def test_latest_daily_count_is_actual_report_count_not_requested_days(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            (root / "daily" / "agent-rag").mkdir(parents=True)
            (root / "daily" / "agent-rag" / "2026-04-30.md").write_text("# Daily\n", encoding="utf-8")

            daily = latest_daily_payload(root, "agent rag", days=3)

            self.assertEqual(daily["count"], 1)


if __name__ == "__main__":
    unittest.main()
