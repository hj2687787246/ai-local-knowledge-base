"""当前文件作用：验证 CLI 暴露 latest-daily 和 related-projects 只读工具。"""

from __future__ import annotations

import json
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path

from ai_local_knowledge_base.cli import main


class CliReadonlyToolTests(unittest.TestCase):
    def test_latest_daily_cli(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            daily_dir = root / "daily" / "agent-rag"
            daily_dir.mkdir(parents=True)
            (daily_dir / "2026-04-30.md").write_text("# Daily\n", encoding="utf-8")

            with redirect_stdout(StringIO()) as stdout:
                exit_code = main(
                    [
                        "latest-daily",
                        "--knowledge-root",
                        str(root),
                        "--topic",
                        "agent rag",
                        "--days",
                        "1",
                    ]
                )

            payload = json.loads(stdout.getvalue())
            self.assertEqual(exit_code, 0)
            self.assertEqual(payload["reports"][0]["relative_path"], "daily/agent-rag/2026-04-30.md")

    def test_related_projects_cli(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            (root / "examples").mkdir(parents=True)
            (root / "examples" / "mcp-local-rag.md").write_text(
                "# MCP Local RAG\nlocal RAG project\n",
                encoding="utf-8",
            )

            with redirect_stdout(StringIO()) as stdout:
                exit_code = main(
                    [
                        "related-projects",
                        "--knowledge-root",
                        str(root),
                        "--topic",
                        "local RAG",
                        "--top-k",
                        "1",
                    ]
                )

            payload = json.loads(stdout.getvalue())
            self.assertEqual(exit_code, 0)
            self.assertEqual(payload["results"][0]["relative_path"], "examples/mcp-local-rag.md")


if __name__ == "__main__":
    unittest.main()
