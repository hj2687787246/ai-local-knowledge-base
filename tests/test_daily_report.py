"""当前文件作用：验证主题日报和 sources JSON 生成。"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from ai_local_knowledge_base.collectors.daily import SourceItem, write_daily_report


class DailyReportTests(unittest.TestCase):
    def test_write_daily_report_outputs_markdown_and_sources_json(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            output_root = Path(temp_dir) / "AI-KB"
            item = SourceItem(
                title="Agentic RAG Example",
                url="https://example.com/agentic-rag",
                source_type="github",
                published_at="2026-04-30",
                fetched_at="2026-04-30T09:00:00+08:00",
                score=0.91,
                tags=("agent", "rag"),
                summary_zh="展示了 agentic RAG 的规划和检索组合。",
                raw_path="inbox/raw-github/agentic-rag.json",
            )

            paths = write_daily_report(
                output_root,
                topic="agent rag",
                date="2026-04-30",
                items=[item],
            )

            daily_text = paths.daily_path.read_text(encoding="utf-8")
            sources_payload = json.loads(paths.sources_path.read_text(encoding="utf-8"))
            self.assertIn("# agent rag 技术日报 2026-04-30", daily_text)
            self.assertIn("Agentic RAG Example", daily_text)
            self.assertEqual(sources_payload["topic"], "agent rag")
            self.assertEqual(sources_payload["items"][0]["url"], "https://example.com/agentic-rag")


if __name__ == "__main__":
    unittest.main()
