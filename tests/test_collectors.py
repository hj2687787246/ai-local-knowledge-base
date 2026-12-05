"""当前文件作用：验证外部来源采集器能标准化为 SourceItem。"""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from ai_local_knowledge_base.collectors.github import parse_github_repositories
from ai_local_knowledge_base.collectors.arxiv import parse_arxiv_entries
from ai_local_knowledge_base.collectors.http import _certifi_cafile
from ai_local_knowledge_base.collectors.hn import parse_hn_hits
from ai_local_knowledge_base.collectors.official import parse_rss_items


class CollectorTests(unittest.TestCase):
    def test_http_uses_available_certifi_bundle(self) -> None:
        cafile = _certifi_cafile()

        self.assertTrue(cafile)
        self.assertTrue(Path(cafile).is_file())

    def test_parse_github_repositories(self) -> None:
        payload = {
            "items": [
                {
                    "full_name": "example/agent-rag",
                    "html_url": "https://github.com/example/agent-rag",
                    "description": "Agentic RAG implementation",
                    "updated_at": "2026-04-30T00:00:00Z",
                    "pushed_at": "2026-04-29T00:00:00Z",
                    "stargazers_count": 128,
                    "forks_count": 12,
                    "topics": ["agent", "rag"],
                }
            ]
        }

        items = parse_github_repositories(json.dumps(payload), topic="agent rag", fetched_at="2026-04-30T09:00:00+08:00")

        self.assertEqual(items[0].title, "example/agent-rag")
        self.assertEqual(items[0].source_type, "github")
        self.assertIn("Agentic RAG", items[0].summary_zh)
        self.assertGreater(items[0].popularity_score, 0)
        self.assertEqual(items[0].popularity_signals["stars"], 128)
        self.assertEqual(items[0].popularity_signals["forks"], 12)
        self.assertEqual(items[0].popularity_signals["pushed_at"], "2026-04-29T00:00:00Z")

    def test_parse_arxiv_entries(self) -> None:
        xml = """<?xml version="1.0"?>
        <feed xmlns="http://www.w3.org/2005/Atom">
          <entry>
            <title>Agentic Retrieval Augmented Generation</title>
            <id>https://arxiv.org/abs/2604.00001</id>
            <updated>2026-04-30T00:00:00Z</updated>
            <summary>Planning improves retrieval quality.</summary>
          </entry>
        </feed>
        """

        items = parse_arxiv_entries(xml, topic="agent rag", fetched_at="2026-04-30T09:00:00+08:00")

        self.assertEqual(items[0].source_type, "paper")
        self.assertEqual(items[0].url, "https://arxiv.org/abs/2604.00001")

    def test_parse_hn_hits(self) -> None:
        payload = {
            "hits": [
                {
                    "title": "MCP RAG discussion",
                    "url": "https://news.ycombinator.com/item?id=1",
                    "created_at": "2026-04-30T00:00:00Z",
                    "points": 42,
                    "num_comments": 7,
                }
            ]
        }

        items = parse_hn_hits(json.dumps(payload), topic="mcp rag", fetched_at="2026-04-30T09:00:00+08:00")

        self.assertEqual(items[0].source_type, "hn")
        self.assertEqual(items[0].title, "MCP RAG discussion")
        self.assertGreater(items[0].popularity_score, 0)
        self.assertEqual(items[0].popularity_signals["points"], 42)
        self.assertEqual(items[0].popularity_signals["comments"], 7)

    def test_parse_official_rss_items(self) -> None:
        xml = """<?xml version="1.0"?>
        <rss><channel>
          <item>
            <title>MCP Specification Update</title>
            <link>https://modelcontextprotocol.io/spec</link>
            <pubDate>Thu, 30 Apr 2026 00:00:00 GMT</pubDate>
            <description>Tools and resources update.</description>
          </item>
        </channel></rss>
        """

        items = parse_rss_items(xml, topic="mcp", fetched_at="2026-04-30T09:00:00+08:00")

        self.assertEqual(items[0].source_type, "official")
        self.assertEqual(items[0].url, "https://modelcontextprotocol.io/spec")

    def test_parse_official_rss_items_uses_url_slug_when_title_is_empty(self) -> None:
        xml = """<?xml version="1.0"?>
        <rss><channel>
          <item>
            <title></title>
            <link>https://www.langchain.com/blog/the-agent-development-lifecycle</link>
            <pubDate>Thu, 21 May 2026 00:00:00 GMT</pubDate>
            <description></description>
          </item>
        </channel></rss>
        """

        items = parse_rss_items(xml, topic="langchain langgraph production", fetched_at="2026-05-21T09:00:00+08:00")

        self.assertEqual(items[0].title, "the agent development lifecycle")
        self.assertIn("官方来源", items[0].summary_zh)


if __name__ == "__main__":
    unittest.main()
