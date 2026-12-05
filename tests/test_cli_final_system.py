"""当前文件作用：验证最终成熟系统的 CLI 可复现命令面。"""

from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from ai_local_knowledge_base.cli import main


class FinalSystemCliTests(unittest.TestCase):
    def test_search_cli_accepts_metadata_filters(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            (root / "cards").mkdir(parents=True)
            (root / "cards" / "official.md").write_text(
                "\n".join(
                    [
                        "---",
                        "title: Official MCP",
                        "tags: [mcp, resource]",
                        "source_type: official",
                        "source_url: https://example.com/official",
                        "updated_at: 2026-04-30",
                        "confidence: high",
                        "---",
                        "# Official MCP",
                        "MCP resource metadata filter.",
                    ]
                ),
                encoding="utf-8",
            )
            (root / "cards" / "blog.md").write_text(
                "\n".join(
                    [
                        "---",
                        "title: Blog MCP",
                        "tags: [mcp, resource]",
                        "source_type: blog",
                        "source_url: https://example.com/blog",
                        "updated_at: 2026-04-30",
                        "confidence: low",
                        "---",
                        "# Blog MCP",
                        "MCP resource metadata filter.",
                    ]
                ),
                encoding="utf-8",
            )

            payload = _run_json(
                [
                    "search",
                    "--knowledge-root",
                    str(root),
                    "--query",
                    "MCP resource",
                    "--tag",
                    "resource",
                    "--source-type",
                    "official",
                    "--min-confidence",
                    "medium",
                ]
            )

            self.assertEqual(payload["count"], 1)
            self.assertEqual(payload["results"][0]["relative_path"], "cards/official.md")

    def test_search_cli_returns_more_candidates_for_codex_context(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            (root / "cards").mkdir(parents=True)
            for index in range(6):
                (root / "cards" / f"context-{index}.md").write_text(
                    f"# Context {index}\n\nCodex candidate context retrieval MCP resource evidence.\n",
                    encoding="utf-8",
                )

            payload = _run_json(
                [
                    "search",
                    "--knowledge-root",
                    str(root),
                    "--query",
                    "Codex candidate context",
                    "--top-k",
                    "2",
                    "--context-k",
                    "6",
                ]
            )

            self.assertEqual(payload["count"], 2)
            self.assertEqual(payload["context_count"], 6)
            self.assertEqual(len(payload["supporting_results"]), 4)

    def test_cards_validate_cli_reports_schema_errors(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            (root / "cards").mkdir(parents=True)
            (root / "cards" / "bad.md").write_text("# Bad\n", encoding="utf-8")

            payload = _run_json(["cards", "validate", "--knowledge-root", str(root)])

            self.assertEqual(payload["card_count"], 1)
            self.assertEqual(payload["invalid_count"], 1)
            self.assertIn("schema_version", payload["results"][0]["errors"])

    def test_resources_and_permissions_cli(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            (root / "cards").mkdir(parents=True)
            (root / "cards" / "resource.md").write_text("# Resource\n", encoding="utf-8")

            resources = _run_json(["resources", "list", "--knowledge-root", str(root)])
            permissions = _run_json(["mcp", "permissions"])

            self.assertEqual(resources["resources"][0]["uri"], "kb://card/cards%2Fresource.md")
            self.assertIn("search_kb_tool", permissions["read_only"])
            self.assertIn("promote_daily_to_card_tool", permissions["write_requires_confirmation"])


def _run_json(argv: list[str]) -> dict[str, object]:
    stdout = io.StringIO()
    with redirect_stdout(stdout):
        exit_code = main(argv)
    if exit_code != 0:
        raise AssertionError(f"CLI exited with {exit_code}: {stdout.getvalue()}")
    return json.loads(stdout.getvalue())


if __name__ == "__main__":
    unittest.main()
