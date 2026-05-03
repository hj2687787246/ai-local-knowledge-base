"""当前文件作用：验证知识新鲜度审计能发现会误导编码的过期资料。"""

from __future__ import annotations

import json
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path

from ai_local_knowledge_base.cli import main
from ai_local_knowledge_base.storage.freshness_audit import build_freshness_audit


class FreshnessAuditTests(unittest.TestCase):
    def test_freshness_audit_blocks_expired_current_high_change_card(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            _write_card(
                root / "cards" / "api" / "openai-api.md",
                title="OpenAI API Usage",
                updated_at="2025-01-01",
                freshness="current",
                confidence="high",
                status="approved",
                tags="[openai, api]",
                body="OpenAI API structured output example.",
            )

            report = build_freshness_audit(root, now="2026-05-03")

            self.assertEqual(report["status"], "fail")
            self.assertEqual(report["blocking_count"], 1)
            self.assertEqual(report["findings"][0]["code"], "expired_current_high_change")

    def test_freshness_audit_does_not_block_old_stable_architecture_note(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            _write_card(
                root / "cards" / "architecture" / "markdown-first.md",
                title="Markdown First Architecture",
                updated_at="2023-01-01",
                freshness="stable",
                confidence="high",
                status="approved",
                tags="[architecture]",
                body="Markdown is the source of truth and derived indexes can be rebuilt.",
            )

            report = build_freshness_audit(root, now="2026-05-03")

            self.assertEqual(report["status"], "ok")
            self.assertEqual(report["blocking_count"], 0)

    def test_freshness_audit_blocks_approved_superseded_knowledge(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            _write_card(
                root / "cards" / "api" / "old-openai-api.md",
                title="Old OpenAI API Usage",
                updated_at="2026-04-01",
                freshness="current",
                confidence="high",
                status="approved",
                tags="[openai, api]",
                body="OpenAI API structured output example.",
                extra_frontmatter=["superseded_by: cards/api/new-openai-api.md"],
            )
            _write_card(
                root / "cards" / "api" / "new-openai-api.md",
                title="New OpenAI API Usage",
                updated_at="2026-04-20",
                freshness="current",
                confidence="high",
                status="approved",
                tags="[openai, api]",
                body="New OpenAI API structured output example.",
            )

            report = build_freshness_audit(root, now="2026-05-03")

            self.assertEqual(report["status"], "fail")
            codes = {finding["code"] for finding in report["findings"]}
            self.assertIn("approved_superseded_knowledge", codes)

    def test_freshness_audit_blocks_approved_contradicted_knowledge(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            _write_card(
                root / "cards" / "mcp" / "mcp-resource-rule.md",
                title="MCP Resource Rule",
                updated_at="2026-04-01",
                freshness="current",
                confidence="high",
                status="approved",
                tags="[mcp]",
                body="MCP resource rule.",
                extra_frontmatter=["contradicted_by: https://modelcontextprotocol.io/spec/latest"],
            )

            report = build_freshness_audit(root, now="2026-05-03")

            self.assertEqual(report["status"], "fail")
            codes = {finding["code"] for finding in report["findings"]}
            self.assertIn("approved_contradicted_knowledge", codes)
            self.assertIn("high_confidence_contradicted_knowledge", codes)

    def test_freshness_audit_outputs_refresh_candidates_for_check_before_implementation(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            _write_card(
                root / "cards" / "langgraph" / "langgraph-production.md",
                title="LangGraph Production",
                updated_at="2026-05-01",
                freshness="check-before-implementation",
                confidence="medium",
                status="candidate",
                tags="[langgraph, agent]",
                body="LangGraph production notes.",
            )

            report = build_freshness_audit(root, now="2026-05-03")

            self.assertEqual(report["status"], "ok")
            self.assertEqual(report["refresh_candidate_count"], 1)
            self.assertEqual(report["refresh_candidates"][0]["reason"], "check_before_implementation")

    def test_freshness_audit_cli_returns_nonzero_for_blocking_findings(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            config_path = Path(temp_dir) / "config.yaml"
            _write_config(config_path, root)
            _write_card(
                root / "cards" / "mcp" / "mcp-sdk.md",
                title="MCP SDK Usage",
                updated_at="2025-01-01",
                freshness="current",
                confidence="high",
                status="approved",
                tags="[mcp, sdk]",
                body="MCP SDK setup.",
            )

            with redirect_stdout(StringIO()) as stdout:
                exit_code = main(
                    [
                        "ops",
                        "freshness-audit",
                        "--config",
                        str(config_path),
                        "--now",
                        "2026-05-03",
                    ]
                )

            payload = json.loads(stdout.getvalue())
            self.assertEqual(exit_code, 1)
            self.assertEqual(payload["status"], "fail")


def _write_card(
    path: Path,
    *,
    title: str,
    updated_at: str,
    freshness: str,
    confidence: str,
    status: str,
    tags: str,
    body: str,
    extra_frontmatter: list[str] | None = None,
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    extra_frontmatter = extra_frontmatter or []
    path.write_text(
        "\n".join(
            [
                "---",
                "schema_version: ai-local-kb-card-v1",
                f"title: {title}",
                f"updated_at: {updated_at}",
                f"confidence: {confidence}",
                f"freshness: {freshness}",
                "source_type: official",
                "source_url: https://example.com",
                f"tags: {tags}",
                f"status: {status}",
                *extra_frontmatter,
                "---",
                f"# {title}",
                body,
            ]
        ),
        encoding="utf-8",
    )


def _write_config(path: Path, root: Path) -> None:
    path.write_text(
        "\n".join(
            [
                f'knowledge_root: "{root.as_posix()}"',
                "",
                "index:",
                f'  manifest_dir: "{(root / "index" / "manifests").as_posix()}"',
                f'  sqlite_dir: "{(root / "index" / "sqlite").as_posix()}"',
                f'  vector_dir: "{(root / "index" / "vector").as_posix()}"',
                '  chunker_version: "markdown-aware-v1"',
                '  embedding_provider: "local-token-v1"',
                '  embedding_model: "local-token-v1"',
                "",
                "retrieval:",
                "  top_k: 5",
                "",
                "collectors:",
                "  enabled_sources: github",
                "",
                "notifications:",
                "  email_enabled: false",
            ]
        ),
        encoding="utf-8",
    )


if __name__ == "__main__":
    unittest.main()
