"""当前文件作用：验证 CLI 能把日报 sources 升级为候选知识卡片。"""

from __future__ import annotations

import json
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path

from ai_local_knowledge_base.cli import main


class CliPromoteTests(unittest.TestCase):
    def test_promote_daily_to_cards_requires_confirmation(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            source_dir = root / "daily" / "mcp"
            source_dir.mkdir(parents=True)
            sources_path = source_dir / "sources-2026-04-30.json"
            sources_path.write_text(
                json.dumps(
                    {
                        "topic": "mcp",
                        "date": "2026-04-30",
                        "items": [
                            {
                                "title": "MCP Tool Boundary",
                                "url": "https://example.com/mcp-tool-boundary",
                                "source_type": "official",
                                "published_at": "2026-04-30",
                                "fetched_at": "2026-04-30T09:00:00+08:00",
                                "score": 0.95,
                                "tags": ["mcp"],
                                "summary_zh": "工具边界。",
                                "raw_path": "",
                            }
                        ],
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )

            with redirect_stdout(StringIO()) as stdout:
                exit_code = main(
                    [
                        "promote",
                        "daily-to-cards",
                        "--knowledge-root",
                        str(root),
                        "--sources-path",
                        str(sources_path),
                        "--topic",
                        "mcp",
                    ]
                )

            payload = json.loads(stdout.getvalue())
            self.assertEqual(exit_code, 0)
            self.assertEqual(payload["status"], "blocked")
            self.assertTrue(payload["requires_confirmation"])
            self.assertEqual(payload["card_count"], 0)
            self.assertEqual(payload["cards"], [])
            self.assertFalse((root / "cards" / "mcp" / "candidate-mcp-tool-boundary.md").exists())

    def test_promote_daily_to_cards_writes_after_confirmation(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            source_dir = root / "daily" / "mcp"
            source_dir.mkdir(parents=True)
            sources_path = source_dir / "sources-2026-04-30.json"
            sources_path.write_text(
                json.dumps(
                    {
                        "topic": "mcp",
                        "date": "2026-04-30",
                        "items": [
                            {
                                "title": "MCP Tool Boundary",
                                "url": "https://example.com/mcp-tool-boundary",
                                "source_type": "official",
                                "published_at": "2026-04-30",
                                "fetched_at": "2026-04-30T09:00:00+08:00",
                                "score": 0.95,
                                "tags": ["mcp"],
                                "summary_zh": "工具边界。",
                                "raw_path": "",
                            }
                        ],
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )

            with redirect_stdout(StringIO()) as stdout:
                exit_code = main(
                    [
                        "promote",
                        "daily-to-cards",
                        "--knowledge-root",
                        str(root),
                        "--sources-path",
                        str(sources_path),
                        "--topic",
                        "mcp",
                        "--confirmed",
                    ]
                )

            payload = json.loads(stdout.getvalue())
            self.assertEqual(exit_code, 0)
            self.assertEqual(payload["status"], "promoted")
            self.assertFalse(payload["requires_confirmation"])
            self.assertEqual(payload["card_count"], 1)
            self.assertTrue(Path(payload["cards"][0]).is_file())


if __name__ == "__main__":
    unittest.main()
