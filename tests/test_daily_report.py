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

    def test_write_daily_report_downranks_stale_high_popularity_sources(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            output_root = Path(temp_dir) / "AI-KB"
            stale_hn = SourceItem(
                title="Old HN Hit",
                url="https://news.ycombinator.com/item?id=old",
                source_type="hn",
                published_at="2024-11-26T16:57:12Z",
                fetched_at="2026-06-07T10:00:00+08:00",
                score=1.0,
                tags=("agent",),
                summary_zh="旧高热度讨论。",
                popularity_score=1.0,
                popularity_signals={"points": 900, "comments": 120},
            )
            fresh_official = SourceItem(
                title="Fresh Official Update",
                url="https://github.blog/changelog/fresh",
                source_type="official",
                published_at="Sun, 07 Jun 2026 01:00:00 GMT",
                fetched_at="2026-06-07T10:00:00+08:00",
                score=0.9,
                tags=("agent",),
                summary_zh="当天官方更新。",
                popularity_score=0.65,
                popularity_signals={"source_type": "official"},
            )

            paths = write_daily_report(
                output_root,
                topic="agent rag",
                date="2026-06-07",
                items=[stale_hn, fresh_official],
            )

            sources_payload = json.loads(paths.sources_path.read_text(encoding="utf-8"))
            self.assertEqual(sources_payload["items"][0]["title"], "Fresh Official Update")

    def test_write_daily_report_downranks_urls_seen_in_previous_daily_sources(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            output_root = Path(temp_dir) / "AI-KB"
            previous_dir = output_root / "daily" / "agent-rag"
            previous_dir.mkdir(parents=True)
            previous_sources = previous_dir / "sources-2026-06-06.json"
            previous_sources.write_text(
                json.dumps(
                    {
                        "topic": "agent rag",
                        "date": "2026-06-06",
                        "items": [{"url": "https://example.com/repeated"}],
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            repeated = SourceItem(
                title="Repeated Item",
                url="https://example.com/repeated",
                source_type="official",
                published_at="2026-06-07",
                fetched_at="2026-06-07T10:00:00+08:00",
                score=0.95,
                tags=("agent",),
                summary_zh="昨天已经出现过。",
                popularity_score=0.8,
            )
            new_item = SourceItem(
                title="New Item",
                url="https://example.com/new",
                source_type="official",
                published_at="2026-06-07",
                fetched_at="2026-06-07T10:00:00+08:00",
                score=0.85,
                tags=("agent",),
                summary_zh="今天新增。",
                popularity_score=0.65,
            )

            paths = write_daily_report(
                output_root,
                topic="agent rag",
                date="2026-06-07",
                items=[repeated, new_item],
            )

            sources_payload = json.loads(paths.sources_path.read_text(encoding="utf-8"))
            self.assertEqual(sources_payload["items"][0]["title"], "New Item")
            repeated_payload = next(item for item in sources_payload["items"] if item["title"] == "Repeated Item")
            self.assertTrue(repeated_payload["seen_in_recent_daily"])


if __name__ == "__main__":
    unittest.main()
