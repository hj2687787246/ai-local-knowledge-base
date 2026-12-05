"""当前文件作用：验证每日运维运行记录写入和 CLI 接口。"""

from __future__ import annotations

import json
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path

from ai_local_knowledge_base.cli import main
from ai_local_knowledge_base.ops.run_record import write_run_record


class OpsRunRecordTests(unittest.TestCase):
    def test_write_run_record_creates_date_json_under_ops_runs(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            payload = {
                "status": "completed",
                "topic": "agent rag",
                "topics": ["agent rag", "llm api streaming"],
                "steps": [{"name": "daily build", "status": "completed"}],
                "paths": {"sources_path": "daily/agent-rag/sources-2026-04-30.json"},
                "topic_runs": [
                    {
                        "topic": "llm api streaming",
                        "paths": {"sources_path": "daily/llm-api-streaming/sources-2026-04-30.json"},
                    }
                ],
                "failed_sources": [{"source": "hn", "error": "timeout"}],
            }

            record_path = write_run_record(root, date="2026-04-30", payload=payload)

            record = json.loads(record_path.read_text(encoding="utf-8"))
            self.assertEqual(record_path, root / "ops" / "runs" / "2026-04-30.json")
            self.assertEqual(record["date"], "2026-04-30")
            self.assertEqual(record["status"], "completed")
            self.assertEqual(record["topics"], ["agent rag", "llm api streaming"])
            self.assertEqual(record["topic_runs"][0]["topic"], "llm api streaming")
            self.assertEqual(record["failed_sources"][0]["source"], "hn")
            self.assertNotIn("email", record)
            self.assertIn("recorded_at", record)

    def test_ops_write_run_record_cli_accepts_payload_json(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            payload_path = Path(temp_dir) / "payload.json"
            payload_path.write_text(
                json.dumps({"status": "completed", "steps": [{"name": "eval", "status": "completed"}]}),
                encoding="utf-8",
            )

            with redirect_stdout(StringIO()) as stdout:
                exit_code = main(
                    [
                        "ops",
                        "write-run-record",
                        "--knowledge-root",
                        str(root),
                        "--date",
                        "2026-04-30",
                        "--payload-path",
                        str(payload_path),
                    ]
                )

            response = json.loads(stdout.getvalue())
            record = json.loads(Path(response["record_path"]).read_text(encoding="utf-8"))
            self.assertEqual(exit_code, 0)
            self.assertEqual(response["status"], "recorded")
            self.assertEqual(record["steps"][0]["name"], "eval")


if __name__ == "__main__":
    unittest.main()
