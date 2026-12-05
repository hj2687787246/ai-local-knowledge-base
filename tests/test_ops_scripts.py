"""当前文件作用：验证每日维护 PowerShell 入口只串联 CLI 命令。"""

from __future__ import annotations

import unittest
from pathlib import Path


class OpsScriptTests(unittest.TestCase):
    def test_daily_maintenance_script_chains_required_cli_steps(self) -> None:
        script_path = Path("scripts/daily-maintenance.ps1")
        script_text = script_path.read_text(encoding="utf-8")

        self.assertIn("daily build", script_text)
        self.assertIn("promote daily-to-cards", script_text)
        self.assertIn("--confirmed", script_text)
        self.assertNotIn("notify daily-email", script_text)
        self.assertIn("index rebuild", script_text)
        self.assertIn("cards validate", script_text)
        self.assertIn("ops freshness-audit", script_text)
        self.assertIn("eval run", script_text)
        self.assertIn("scan_control_chars.py", script_text)
        self.assertIn("ops write-run-record", script_text)
        self.assertNotIn("AI_KB_SMTP_PASSWORD=", script_text)

    def test_daily_maintenance_script_does_not_hydrate_email_or_api_secrets(self) -> None:
        script_path = Path("scripts/daily-maintenance.ps1")
        script_text = script_path.read_text(encoding="utf-8")

        self.assertNotIn("Import-EnvFromScopes", script_text)
        self.assertNotIn("AI_KB_SMTP_PASSWORD", script_text)
        self.assertNotIn("MIMO_API_KEY", script_text)
        self.assertNotIn("DASHSCOPE_API_KEY", script_text)
        self.assertNotIn("sk-", script_text)

    def test_daily_maintenance_script_runs_from_repo_root_for_scheduled_tasks(self) -> None:
        script_path = Path("scripts/daily-maintenance.ps1")
        script_text = script_path.read_text(encoding="utf-8")

        self.assertIn("$RepoRoot", script_text)
        self.assertIn("$PSScriptRoot", script_text)
        self.assertIn("Set-Location -LiteralPath $RepoRoot", script_text)

    def test_daily_maintenance_script_uses_configured_ai_app_topics(self) -> None:
        script_path = Path("scripts/daily-maintenance.ps1")
        script_text = script_path.read_text(encoding="utf-8")

        self.assertIn("Get-CollectionTopicsFromConfig", script_text)
        self.assertIn("$ActiveTopics", script_text)
        self.assertIn("foreach ($CurrentTopic in $ActiveTopics)", script_text)
        self.assertIn("ai application architecture", script_text)
        self.assertIn("llm api structured output streaming", script_text)
        self.assertIn("rag evaluation fts retrieval rerank", script_text)
        self.assertIn("topic_runs", script_text)
        self.assertIn("Write-DigestSourcesJson", script_text)
        self.assertIn("digest_sources_path", script_text)
        self.assertNotIn('Invoke-AiKbJsonCommand -Name "notify daily-email"', script_text)
        self.assertNotIn('Invoke-AiKbJsonCommand -Name "notify daily-email: $CurrentTopic"', script_text)

    def test_daily_maintenance_script_defaults_to_repo_venv_python(self) -> None:
        script_path = Path("scripts/daily-maintenance.ps1")
        script_text = script_path.read_text(encoding="utf-8")

        self.assertIn(
            '[string]$Python = "D:\\Develop\\Projects\\ai-local-knowledge-base\\.venv\\Scripts\\python.exe"',
            script_text,
        )
        self.assertNotIn("codex-primary-runtime\\dependencies\\python\\python.exe", script_text)

    def test_daily_maintenance_script_has_no_email_failure_policy(self) -> None:
        script_path = Path("scripts/daily-maintenance.ps1")
        script_text = script_path.read_text(encoding="utf-8")

        self.assertNotIn("$NonBlockingSteps", script_text)
        self.assertNotIn('"notify daily-email"', script_text)
        self.assertIn('$status = if (($steps | Where-Object { $_.status -eq "failed" }).Count -eq 0)', script_text)


if __name__ == "__main__":
    unittest.main()
