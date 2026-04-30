"""当前文件作用：验证采集器配置、限量、失败降级和失败记录。"""

from __future__ import annotations

import unittest

from ai_local_knowledge_base.collectors.daily import SourceItem
from ai_local_knowledge_base.collectors.pipeline import CollectorPolicy, collect_topic_sources


class CollectorPipelineTests(unittest.TestCase):
    def test_collect_topic_sources_limits_items_and_records_failures(self) -> None:
        def ok_collector(topic: str, *, limit: int) -> list[SourceItem]:
            return [
                SourceItem(
                    title=f"{topic}-{index}",
                    url=f"https://example.com/{index}",
                    source_type="github",
                    published_at="2026-04-30",
                    fetched_at="2026-04-30T09:00:00+08:00",
                    score=0.8,
                    tags=("agent", "rag"),
                    summary_zh="可配置采集来源。",
                )
                for index in range(limit + 2)
            ]

        def bad_collector(topic: str, *, limit: int) -> list[SourceItem]:
            raise RuntimeError("rate limited")

        report = collect_topic_sources(
            "agent rag",
            policy=CollectorPolicy(enabled_sources=("github", "arxiv"), default_limit=2, timeout_seconds=5),
            collectors={"github": ok_collector, "arxiv": bad_collector},
        )

        self.assertEqual(len(report.items), 2)
        self.assertEqual(report.failed_sources[0]["source"], "arxiv")
        self.assertIn("rate limited", report.failed_sources[0]["error"])


if __name__ == "__main__":
    unittest.main()
