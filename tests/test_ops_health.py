"""当前文件作用：验证运行态健康检查和状态摘要 CLI。"""

from __future__ import annotations

import json
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from ai_local_knowledge_base.cli import main
from ai_local_knowledge_base.ops.health import _check_scheduled_task
from ai_local_knowledge_base.ops.run_record import write_run_record
from ai_local_knowledge_base.storage.manifest import build_manifest_records, save_manifest_records, scan_markdown_files
from ai_local_knowledge_base.storage.sqlite_index import rebuild_sqlite_index


class OpsHealthTests(unittest.TestCase):
    def test_scheduled_task_check_fails_when_last_result_is_not_zero(self) -> None:
        completed = type(
            "CompletedProcess",
            (),
            {
                "returncode": 0,
                "stdout": '\n'.join(
                    [
                        '"TaskName","Last Run Time","Last Result","Status"',
                        '"\\AI-KB-Daily-Maintenance","2026/5/3 10:00:01","-1073741510","Ready"',
                    ]
                ),
                "stderr": "",
            },
        )()

        with (
            patch("ai_local_knowledge_base.ops.health.platform.system", return_value="Windows"),
            patch("ai_local_knowledge_base.ops.health.subprocess.run", return_value=completed),
        ):
            result = _check_scheduled_task("AI-KB-Daily-Maintenance", skip=False)

        self.assertEqual(result["status"], "fail")
        self.assertEqual(result["summary"], "scheduled task last run failed")
        self.assertEqual(result["last_result"], -1073741510)

    def test_ops_health_passes_when_runtime_control_plane_is_current(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            config_path = _write_config(Path(temp_dir), root)
            _write_valid_card(root)
            _rebuild_indexes(root)
            write_run_record(
                root,
                date="2026-05-03",
                payload={
                    "status": "completed",
                    "recorded_at": "2026-05-03T09:58:00+08:00",
                    "steps": [
                        {"name": "daily build: ops health", "status": "completed", "payload": {"item_count": 3}},
                        {"name": "index rebuild", "status": "completed"},
                    ],
                    "email": {"status": "sent", "summarizer_status": "xiaomi_mimo_chat"},
                    "eval": _passing_eval_report(),
                },
            )

            with redirect_stdout(StringIO()) as stdout:
                exit_code = main(
                    [
                        "ops",
                        "health",
                        "--config",
                        str(config_path),
                        "--now",
                        "2026-05-03T10:00:00+08:00",
                        "--skip-scheduled-task",
                    ]
                )

            payload = json.loads(stdout.getvalue())
            self.assertEqual(exit_code, 0)
            self.assertEqual(payload["status"], "healthy")
            self.assertEqual(payload["checks"]["sqlite_schema"]["status"], "ok")
            self.assertEqual(payload["checks"]["manifest"]["status"], "ok")
            self.assertNotIn("vector_index", payload["checks"])
            self.assertEqual(payload["checks"]["latest_run"]["status"], "ok")
            self.assertEqual(payload["checks"]["collection_output"]["status"], "ok")
            self.assertEqual(payload["checks"]["email_delivery"]["status"], "ok")
            self.assertEqual(payload["checks"]["model_summary"]["status"], "ok")
            self.assertEqual(payload["checks"]["eval_quality"]["status"], "ok")
            self.assertEqual(payload["checks"]["freshness_audit"]["refresh_candidate_count"], 0)

    def test_ops_health_fails_when_latest_run_is_stale(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            config_path = _write_config(Path(temp_dir), root)
            _write_valid_card(root)
            _rebuild_indexes(root)
            write_run_record(
                root,
                date="2026-05-01",
                payload={
                    "status": "completed",
                    "recorded_at": "2026-05-01T10:00:00+08:00",
                    "steps": [{"name": "index rebuild", "status": "completed"}],
                },
            )

            with redirect_stdout(StringIO()) as stdout:
                exit_code = main(
                    [
                        "ops",
                        "health",
                        "--config",
                        str(config_path),
                        "--now",
                        "2026-05-03T10:00:00+08:00",
                        "--max-run-age-hours",
                        "26",
                        "--skip-scheduled-task",
                    ]
                )

            payload = json.loads(stdout.getvalue())
            self.assertEqual(exit_code, 1)
            self.assertEqual(payload["status"], "unhealthy")
            self.assertEqual(payload["checks"]["latest_run"]["status"], "fail")

    def test_ops_health_fails_when_eval_quality_regresses(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            config_path = _write_config(Path(temp_dir), root)
            _write_valid_card(root)
            _rebuild_indexes(root)
            eval_report = _passing_eval_report()
            eval_report["top_k_hit_rate"] = 0.75
            eval_report["must_not_include_violation_count"] = 1
            write_run_record(
                root,
                date="2026-05-03",
                payload={
                    "status": "completed",
                    "recorded_at": "2026-05-03T09:58:00+08:00",
                    "steps": [
                        {"name": "daily build: ops health", "status": "completed", "payload": {"item_count": 3}},
                        {"name": "index rebuild", "status": "completed"},
                    ],
                    "email": {"status": "sent", "summarizer_status": "xiaomi_mimo_chat"},
                    "eval": eval_report,
                },
            )

            with redirect_stdout(StringIO()) as stdout:
                exit_code = main(
                    [
                        "ops",
                        "health",
                        "--config",
                        str(config_path),
                        "--now",
                        "2026-05-03T10:00:00+08:00",
                        "--skip-scheduled-task",
                    ]
                )

            payload = json.loads(stdout.getvalue())
            self.assertEqual(exit_code, 1)
            self.assertEqual(payload["status"], "unhealthy")
            self.assertEqual(payload["checks"]["eval_quality"]["status"], "fail")
            failed_metrics = {failure["metric"] for failure in payload["checks"]["eval_quality"]["failures"]}
            self.assertIn("top_k_hit_rate", failed_metrics)
            self.assertIn("must_not_include_violation_count", failed_metrics)

    def test_ops_health_fails_when_freshness_audit_has_blocking_findings(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            config_path = _write_config(Path(temp_dir), root)
            _write_valid_card(root)
            _write_expired_high_change_card(root)
            _rebuild_indexes(root)
            write_run_record(
                root,
                date="2026-05-03",
                payload={
                    "status": "completed",
                    "recorded_at": "2026-05-03T09:58:00+08:00",
                    "steps": [
                        {"name": "daily build: ops health", "status": "completed", "payload": {"item_count": 3}},
                        {"name": "index rebuild", "status": "completed"},
                    ],
                    "email": {"status": "sent", "summarizer_status": "xiaomi_mimo_chat"},
                    "eval": _passing_eval_report(),
                },
            )

            with redirect_stdout(StringIO()) as stdout:
                exit_code = main(
                    [
                        "ops",
                        "health",
                        "--config",
                        str(config_path),
                        "--now",
                        "2026-05-03T10:00:00+08:00",
                        "--skip-scheduled-task",
                    ]
                )

            payload = json.loads(stdout.getvalue())
            self.assertEqual(exit_code, 1)
            self.assertEqual(payload["checks"]["freshness_audit"]["status"], "fail")

    def test_ops_health_fails_when_collection_or_email_is_only_dry_run(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            config_path = _write_config(Path(temp_dir), root)
            _write_valid_card(root)
            _rebuild_indexes(root)
            write_run_record(
                root,
                date="2026-05-03",
                payload={
                    "status": "completed",
                    "recorded_at": "2026-05-03T09:58:00+08:00",
                    "steps": [
                        {"name": "daily build: ops health", "status": "completed", "payload": {"item_count": 0}},
                        {"name": "index rebuild", "status": "completed"},
                    ],
                    "email": {"status": "dry_run", "summarizer_status": "xiaomi_mimo_chat_error:RuntimeError"},
                    "eval": _passing_eval_report(),
                },
            )

            with redirect_stdout(StringIO()) as stdout:
                exit_code = main(
                    [
                        "ops",
                        "health",
                        "--config",
                        str(config_path),
                        "--now",
                        "2026-05-03T10:00:00+08:00",
                        "--skip-scheduled-task",
                    ]
                )

            payload = json.loads(stdout.getvalue())
            self.assertEqual(exit_code, 1)
            self.assertEqual(payload["checks"]["collection_output"]["status"], "fail")
            self.assertEqual(payload["checks"]["email_delivery"]["status"], "fail")
            self.assertEqual(payload["checks"]["model_summary"]["status"], "fail")

    def test_ops_health_omits_email_checks_when_notifications_disabled(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            config_path = _write_config(Path(temp_dir), root, email_enabled=False, summarizer_enabled=False)
            _write_valid_card(root)
            _rebuild_indexes(root)
            write_run_record(
                root,
                date="2026-05-03",
                payload={
                    "status": "completed",
                    "recorded_at": "2026-05-03T09:58:00+08:00",
                    "steps": [
                        {"name": "daily build: ops health", "status": "completed", "payload": {"item_count": 3}},
                        {"name": "index rebuild", "status": "completed"},
                    ],
                    "eval": _passing_eval_report(),
                },
            )

            with redirect_stdout(StringIO()) as stdout:
                exit_code = main(
                    [
                        "ops",
                        "status",
                        "--config",
                        str(config_path),
                        "--now",
                        "2026-05-03T10:00:00+08:00",
                        "--skip-scheduled-task",
                    ]
                )

            payload = json.loads(stdout.getvalue())
            self.assertEqual(exit_code, 0)
            self.assertNotIn("email_delivery", payload["health"])
            self.assertNotIn("model_summary", payload["health"])

    def test_ops_status_reports_latest_run_without_failing_process(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            config_path = _write_config(Path(temp_dir), root)
            _write_valid_card(root)
            _rebuild_indexes(root)
            write_run_record(
                root,
                date="2026-05-03",
                payload={"status": "completed", "recorded_at": "2026-05-03T09:58:00+08:00"},
            )

            with redirect_stdout(StringIO()) as stdout:
                exit_code = main(
                    [
                        "ops",
                        "status",
                        "--config",
                        str(config_path),
                        "--now",
                        "2026-05-03T10:00:00+08:00",
                        "--skip-scheduled-task",
                    ]
                )

            payload = json.loads(stdout.getvalue())
            self.assertEqual(exit_code, 0)
            self.assertEqual(payload["latest_run"]["date"], "2026-05-03")
            self.assertNotIn("email", payload["latest_run"])
            self.assertIn("health", payload)


def _write_valid_card(root: Path) -> None:
    (root / "cards").mkdir(parents=True)
    (root / "cards" / "health.md").write_text(
        "\n".join(
            [
                "---",
                "schema_version: ai-local-kb-card-v1",
                "title: Health Check",
                "updated_at: 2026-05-03",
                "confidence: high",
                "freshness: stable",
                "source_type: project",
                "source: tests",
                "tags: [ops]",
                "status: approved",
                "---",
                "# Health Check",
                "Runtime health control plane.",
            ]
        ),
        encoding="utf-8",
    )


def _write_expired_high_change_card(root: Path) -> None:
    (root / "cards" / "api").mkdir(parents=True)
    (root / "cards" / "api" / "openai.md").write_text(
        "\n".join(
            [
                "---",
                "schema_version: ai-local-kb-card-v1",
                "title: OpenAI API Usage",
                "updated_at: 2025-01-01",
                "confidence: high",
                "freshness: current",
                "source_type: official",
                "source_url: https://example.com/openai",
                "tags: [openai, api]",
                "status: approved",
                "---",
                "# OpenAI API Usage",
                "High-change API usage must be reviewed.",
            ]
        ),
        encoding="utf-8",
    )


def _write_config(
    temp_root: Path,
    knowledge_root: Path,
    *,
    email_enabled: bool = True,
    summarizer_enabled: bool = True,
) -> Path:
    config_path = temp_root / "config.yaml"
    config_path.write_text(
        "\n".join(
            [
                f'knowledge_root: "{knowledge_root.as_posix()}"',
                "",
                "index:",
                f'  manifest_dir: "{(knowledge_root / "index" / "manifests").as_posix()}"',
                f'  sqlite_dir: "{(knowledge_root / "index" / "sqlite").as_posix()}"',
                '  chunker_version: "markdown-aware-v1"',
                "",
                "retrieval:",
                "  top_k: 5",
                "  context_k: 20",
                "  require_source: true",
                "  require_updated_at: true",
                "  rerank_enabled: true",
                "",
                "collectors:",
                "  enabled_sources: github",
                "  official_rss:",
                "  collection_topics: ops health",
                "  default_limit: 10",
                "  timeout_seconds: 20",
                "  rate_limit_seconds: 0",
                "  continue_on_failure: true",
                "",
                "notifications:",
                f"  email_enabled: {str(email_enabled).lower()}",
                '  smtp_host: ""',
                "  smtp_port: 587",
                '  smtp_username: ""',
                '  smtp_password_env: "AI_KB_SMTP_PASSWORD"',
                '  email_from: ""',
                '  email_to: ""',
                "  use_tls: true",
                "  dry_run: true",
                f"  summarizer_enabled: {str(summarizer_enabled).lower()}",
                '  summarizer_provider: "xiaomi_mimo_chat"',
                "",
                "exclude_patterns:",
                '  - ".git/**"',
            ]
        ),
        encoding="utf-8",
    )
    return config_path


def _passing_eval_report() -> dict[str, float]:
    return {
        "question_count": 20,
        "top_k_hit_rate": 1.0,
        "mrr": 0.95,
        "source_completeness": 1.0,
        "sensitive_leakage_count": 0,
        "stale_knowledge_hit_count": 0,
        "must_not_include_violation_count": 0,
        "answer_point_coverage": 1.0,
    }


def _rebuild_indexes(root: Path) -> None:
    files = scan_markdown_files(root)
    records = build_manifest_records(
        files,
        root,
        chunker_version="markdown-aware-v1",
    )
    save_manifest_records(records, root / "index" / "manifests" / "manifest.json")
    rebuild_sqlite_index(root, root / "index" / "sqlite" / "kb.sqlite3")


if __name__ == "__main__":
    unittest.main()
