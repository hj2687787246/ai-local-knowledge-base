"""当前文件作用：验证 latest_daily 和 find_related_projects 只读工具。"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from ai_local_knowledge_base.retrieval.tools import find_related_projects, latest_daily


class ReadonlyToolTests(unittest.TestCase):
    def test_latest_daily_lists_recent_reports(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            daily_dir = root / "daily" / "agent-rag"
            daily_dir.mkdir(parents=True)
            (daily_dir / "2026-04-29.md").write_text("# old\n", encoding="utf-8")
            (daily_dir / "2026-04-30.md").write_text("# new\n", encoding="utf-8")

            reports = latest_daily(root, "agent rag", days=1)

            self.assertEqual(reports[0]["relative_path"], "daily/agent-rag/2026-04-30.md")
            self.assertEqual(len(reports), 1)

    def test_find_related_projects_prefers_examples_and_project_notes(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            (root / "examples" / "github").mkdir(parents=True)
            (root / "project-notes" / "Agent").mkdir(parents=True)
            (root / "cards").mkdir(parents=True)
            (root / "examples" / "github" / "mcp-local-rag.md").write_text(
                "# mcp-local-rag\nMCP local RAG example project.\n",
                encoding="utf-8",
            )
            (root / "cards" / "general.md").write_text("# MCP\nRAG note.\n", encoding="utf-8")

            projects = find_related_projects(root, "MCP local RAG", top_k=5)

            self.assertEqual(projects[0]["relative_path"], "examples/github/mcp-local-rag.md")


if __name__ == "__main__":
    unittest.main()
