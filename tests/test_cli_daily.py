"""当前文件作用：验证 CLI 能从 sources JSON 生成主题日报。"""

from __future__ import annotations

import json
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from ai_local_knowledge_base.cli import main
from ai_local_knowledge_base.collectors.daily import SourceItem
from ai_local_knowledge_base.collectors.pipeline import CollectionReport
from ai_local_knowledge_base.curators.cards import promote_sources_to_candidate_cards
from ai_local_knowledge_base.retrieval.search import SearchFilters, search_kb
from ai_local_knowledge_base.storage.manifest import build_manifest_records, save_manifest_records, scan_markdown_files
from ai_local_knowledge_base.storage.sqlite_index import rebuild_sqlite_index


class CliDailyTests(unittest.TestCase):
    def test_daily_build_from_sources_json(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            sources = Path(temp_dir) / "sources.json"
            sources.write_text(
                json.dumps(
                    {
                        "topic": "agent rag",
                        "date": "2026-04-30",
                        "items": [
                            {
                                "title": "Agentic RAG Example",
                                "url": "https://example.com/agentic-rag",
                                "source_type": "blog",
                                "published_at": "2026-04-30",
                                "fetched_at": "2026-04-30T09:00:00+08:00",
                                "score": 0.7,
                                "tags": ["agent", "rag"],
                                "summary_zh": "候选素材。",
                                "raw_path": "",
                            }
                        ],
                        "failed_sources": [{"source": "hn", "error": "timeout"}],
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )

            with redirect_stdout(StringIO()) as stdout:
                exit_code = main(
                    [
                        "daily",
                        "build",
                        "--knowledge-root",
                        str(root),
                        "--topic",
                        "agent rag",
                        "--date",
                        "2026-04-30",
                        "--sources-path",
                        str(sources),
                    ]
                )

            payload = json.loads(stdout.getvalue())
            self.assertEqual(exit_code, 0)
            self.assertTrue(Path(payload["daily_path"]).is_file())
            self.assertTrue(Path(payload["sources_path"]).is_file())
            rebuilt_sources = json.loads(Path(payload["sources_path"]).read_text(encoding="utf-8"))
            self.assertEqual(rebuilt_sources["failed_sources"], [{"source": "hn", "error": "timeout"}])

    def test_daily_build_keeps_successful_sources_when_one_collector_fails(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            github_item = SourceItem(
                title="GitHub RAG",
                url="https://github.com/example/rag",
                source_type="github",
                published_at="2026-04-30",
                fetched_at="2026-04-30T09:00:00+08:00",
                score=0.8,
                tags=("rag",),
                summary_zh="可用来源。",
            )

            with (
                patch("ai_local_knowledge_base.cli.collect_github_repositories", return_value=[github_item]),
                patch("ai_local_knowledge_base.cli.collect_arxiv_entries", side_effect=RuntimeError("cert failed")),
                patch("ai_local_knowledge_base.cli.collect_hn_hits", return_value=[]),
                redirect_stdout(StringIO()) as stdout,
            ):
                exit_code = main(
                    [
                        "daily",
                        "build",
                        "--knowledge-root",
                        str(root),
                        "--topic",
                        "agent rag",
                        "--date",
                        "2026-04-30",
                        "--sources",
                        "github",
                        "arxiv",
                        "hn",
                    ]
                )

            payload = json.loads(stdout.getvalue())
            self.assertEqual(exit_code, 0)
            self.assertEqual(payload["item_count"], 1)
            self.assertEqual(payload["failed_sources"], [{"source": "arxiv", "error": "cert failed"}])

    def test_daily_build_uses_collectors_config_pipeline(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            config = Path(temp_dir) / "config.yaml"
            config.write_text(
                "\n".join(
                    [
                        f'knowledge_root: "{root.as_posix()}"',
                        "",
                        "index:",
                        f'  manifest_dir: "{(root / "index" / "manifests").as_posix()}"',
                        f'  sqlite_dir: "{(root / "index" / "sqlite").as_posix()}"',
                        "  chunker_version: markdown-aware-v1",
                        "",
                        "retrieval:",
                        "  top_k: 5",
                        "  context_k: 20",
                        "  require_source: true",
                        "  require_updated_at: true",
                        "  rerank_enabled: true",
                        "",
                        "collectors:",
                        "  enabled_sources: github,arxiv",
                        "  official_rss: https://docs.example.com/feed.xml",
                        "  default_limit: 1",
                        "  timeout_seconds: 7",
                        "  rate_limit_seconds: 0",
                        "  continue_on_failure: false",
                        "",
                        "exclude_patterns:",
                        "  - .git/**",
                    ]
                ),
                encoding="utf-8",
            )
            github_item = SourceItem(
                title="Configured GitHub RAG",
                url="https://github.com/example/configured-rag",
                source_type="github",
                published_at="2026-04-30",
                fetched_at="2026-04-30T09:00:00+08:00",
                score=0.8,
                tags=("rag",),
                summary_zh="配置化来源。",
            )

            with (
                patch(
                    "ai_local_knowledge_base.cli.collect_topic_sources",
                    create=True,
                    return_value=CollectionReport(items=[github_item], failed_sources=[{"source": "arxiv", "error": "blocked"}]),
                ) as collect_topic_sources,
                redirect_stdout(StringIO()) as stdout,
            ):
                exit_code = main(
                    [
                        "daily",
                        "build",
                        "--config",
                        str(config),
                        "--topic",
                        "agent rag",
                        "--date",
                        "2026-04-30",
                    ]
                )

            payload = json.loads(stdout.getvalue())
            self.assertEqual(exit_code, 0)
            self.assertEqual(payload["item_count"], 1)
            self.assertEqual(payload["failed_sources"], [{"source": "arxiv", "error": "blocked"}])
            policy = collect_topic_sources.call_args.kwargs["policy"]
            self.assertEqual(policy.enabled_sources, ("github", "arxiv", "official:https://docs.example.com/feed.xml"))
            self.assertEqual(policy.default_limit, 1)
            self.assertEqual(policy.timeout_seconds, 7)
            self.assertFalse(policy.continue_on_failure)
            collectors = collect_topic_sources.call_args.kwargs["collectors"]
            self.assertIn("official:https://docs.example.com/feed.xml", collectors)

    def test_daily_build_cli_official_rss_overrides_config_rss(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            config = Path(temp_dir) / "config.yaml"
            config.write_text(
                "\n".join(
                    [
                        f'knowledge_root: "{root.as_posix()}"',
                        "",
                        "index:",
                        f'  manifest_dir: "{(root / "index" / "manifests").as_posix()}"',
                        f'  sqlite_dir: "{(root / "index" / "sqlite").as_posix()}"',
                        "  chunker_version: markdown-aware-v1",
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
                        "  official_rss: https://config.example.com/rss.xml",
                        "  default_limit: 1",
                        "  timeout_seconds: 7",
                        "  rate_limit_seconds: 0",
                        "  continue_on_failure: true",
                        "",
                        "exclude_patterns:",
                        "  - .git/**",
                    ]
                ),
                encoding="utf-8",
            )

            with (
                patch(
                    "ai_local_knowledge_base.cli.collect_topic_sources",
                    create=True,
                    return_value=CollectionReport(items=[], failed_sources=[]),
                ) as collect_topic_sources,
                redirect_stdout(StringIO()),
            ):
                exit_code = main(
                    [
                        "daily",
                        "build",
                        "--config",
                        str(config),
                        "--topic",
                        "agent rag",
                        "--date",
                        "2026-04-30",
                        "--official-rss",
                        "https://cli.example.com/rss.xml",
                    ]
                )

            self.assertEqual(exit_code, 0)
            policy = collect_topic_sources.call_args.kwargs["policy"]
            self.assertEqual(policy.enabled_sources, ("github", "official:https://cli.example.com/rss.xml"))
            collectors = collect_topic_sources.call_args.kwargs["collectors"]
            self.assertIn("official:https://cli.example.com/rss.xml", collectors)
            self.assertNotIn("official:https://config.example.com/rss.xml", collectors)

    def test_daily_build_expands_official_source_to_configured_rss_urls(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            config = Path(temp_dir) / "config.yaml"
            config.write_text(
                "\n".join(
                    [
                        f'knowledge_root: "{root.as_posix()}"',
                        "",
                        "index:",
                        f'  manifest_dir: "{(root / "index" / "manifests").as_posix()}"',
                        f'  sqlite_dir: "{(root / "index" / "sqlite").as_posix()}"',
                        "  chunker_version: markdown-aware-v1",
                        "",
                        "retrieval:",
                        "  top_k: 5",
                        "  context_k: 20",
                        "  require_source: true",
                        "  require_updated_at: true",
                        "  rerank_enabled: true",
                        "",
                        "collectors:",
                        "  enabled_sources: github,official",
                        "  official_rss: https://docs.example.com/rss.xml",
                        "  default_limit: 1",
                        "  timeout_seconds: 7",
                        "  rate_limit_seconds: 0",
                        "  continue_on_failure: true",
                        "",
                        "exclude_patterns:",
                        "  - .git/**",
                    ]
                ),
                encoding="utf-8",
            )

            with (
                patch(
                    "ai_local_knowledge_base.cli.collect_topic_sources",
                    create=True,
                    return_value=CollectionReport(items=[], failed_sources=[]),
                ) as collect_topic_sources,
                redirect_stdout(StringIO()),
            ):
                exit_code = main(
                    [
                        "daily",
                        "build",
                        "--config",
                        str(config),
                        "--topic",
                        "agent rag",
                        "--date",
                        "2026-04-30",
                    ]
                )

            self.assertEqual(exit_code, 0)
            policy = collect_topic_sources.call_args.kwargs["policy"]
            self.assertEqual(policy.enabled_sources, ("github", "official:https://docs.example.com/rss.xml"))

    def test_official_daily_sources_promote_to_searchable_official_cards(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            sources = Path(temp_dir) / "official-sources.json"
            sources.write_text(
                json.dumps(
                    {
                        "topic": "mcp server resources tools",
                        "date": "2026-05-21",
                        "items": [
                            {
                                "title": "MCP Official Resource Update",
                                "url": "https://modelcontextprotocol.io/spec/latest",
                                "source_type": "official",
                                "published_at": "2026-05-21",
                                "fetched_at": "2026-05-21T09:00:00+08:00",
                                "score": 0.9,
                                "tags": ["mcp", "server", "resources", "tools"],
                                "summary_zh": "官方来源，适合作为 MCP resource 依据。",
                                "raw_path": "",
                            }
                        ],
                        "failed_sources": [],
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )

            with redirect_stdout(StringIO()) as stdout:
                exit_code = main(
                    [
                        "daily",
                        "build",
                        "--knowledge-root",
                        str(root),
                        "--topic",
                        "mcp server resources tools",
                        "--date",
                        "2026-05-21",
                        "--sources-path",
                        str(sources),
                    ]
                )
            payload = json.loads(stdout.getvalue())
            self.assertEqual(exit_code, 0)
            cards = promote_sources_to_candidate_cards(
                root,
                Path(payload["sources_path"]),
                topic="mcp server resources tools",
            )
            files = scan_markdown_files(root)
            records = build_manifest_records(
                files,
                root,
                chunker_version="markdown-aware-v1",
            )
            save_manifest_records(records, root / "index" / "manifests" / "manifest.json")
            rebuild_sqlite_index(root, root / "index" / "sqlite" / "kb.sqlite3")

            results = search_kb(
                root,
                "MCP official resource",
                top_k=3,
                filters=SearchFilters(source_types=("official",)),
            )

            self.assertEqual(len(cards), 1)
            self.assertEqual(results[0].source_type, "official")
            self.assertEqual(results[0].relative_path, "cards/mcp-server-resources-tools/candidate-mcp-official-resource-update.md")


if __name__ == "__main__":
    unittest.main()
