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

    def test_write_daily_report_orders_by_popularity_aware_final_score(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            output_root = Path(temp_dir) / "AI-KB"
            cold_item = SourceItem(
                title="Cold But Relevant",
                url="https://example.com/cold",
                source_type="blog",
                published_at="2026-04-30",
                fetched_at="2026-04-30T09:00:00+08:00",
                score=0.95,
                tags=("rag",),
                summary_zh="相关但热度较低。",
                popularity_score=0.0,
                popularity_signals={"views": 0},
            )
            hot_item = SourceItem(
                title="Hot Implementation",
                url="https://github.com/example/hot-rag",
                source_type="github",
                published_at="2026-04-30",
                fetched_at="2026-04-30T09:00:00+08:00",
                score=0.70,
                tags=("rag",),
                summary_zh="热度较高且可借鉴。",
                popularity_score=1.0,
                popularity_signals={"stars": 1200, "forks": 80},
            )

            paths = write_daily_report(
                output_root,
                topic="agent rag",
                date="2026-04-30",
                items=[cold_item, hot_item],
            )

            daily_text = paths.daily_path.read_text(encoding="utf-8")
            sources_payload = json.loads(paths.sources_path.read_text(encoding="utf-8"))
            self.assertEqual(sources_payload["items"][0]["title"], "Hot Implementation")
            self.assertIn('"popularity_score": 1.0', paths.sources_path.read_text(encoding="utf-8"))
            self.assertEqual(sources_payload["items"][0]["popularity_signals"]["stars"], 1200)
            self.assertIn("热度评分：1.00", daily_text)
            self.assertIn("热度信号：stars=1200, forks=80", daily_text)

    def test_write_daily_report_persists_failed_sources(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            output_root = Path(temp_dir) / "AI-KB"

            paths = write_daily_report(
                output_root,
                topic="agent rag",
                date="2026-04-30",
                items=[],
                failed_sources=[{"source": "hn", "error": "timeout"}],
            )

            daily_text = paths.daily_path.read_text(encoding="utf-8")
            sources_payload = json.loads(paths.sources_path.read_text(encoding="utf-8"))
            self.assertEqual(sources_payload["failed_sources"], [{"source": "hn", "error": "timeout"}])
            self.assertIn("## 失败来源", daily_text)
            self.assertIn("单源失败不阻断", daily_text)
            self.assertIn("hn：timeout", daily_text)


if __name__ == "__main__":
    unittest.main()
