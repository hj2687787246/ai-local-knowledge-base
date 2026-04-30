"""当前文件作用：验证每日维护 PowerShell 入口只串联 CLI 命令。"""

from __future__ import annotations

import unittest
from pathlib import Path


class OpsScriptTests(unittest.TestCase):
    def test_daily_maintenance_script_chains_required_cli_steps(self) -> None:
        script_path = Path("scripts/daily-maintenance.ps1")
        script_text = script_path.read_text(encoding="utf-8")

        self.assertIn("daily build", script_text)
        self.assertIn("notify daily-email", script_text)
        self.assertIn("index rebuild", script_text)
        self.assertIn("cards validate", script_text)
        self.assertIn("eval run", script_text)
        self.assertIn("scan_control_chars.py", script_text)
        self.assertIn("ops write-run-record", script_text)
        self.assertNotIn("AI_KB_SMTP_PASSWORD=", script_text)
        self.assertNotIn("smtp_password", script_text.lower())


if __name__ == "__main__":
    unittest.main()
