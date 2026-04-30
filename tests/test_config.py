"""当前文件作用：验证配置文件加载和路径解析。"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from ai_local_knowledge_base.config import load_config


class ConfigTests(unittest.TestCase):
    def test_load_config_parses_nested_sections_and_lists(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            config_path = Path(temp_dir) / "default.yaml"
            config_path.write_text(
                "\n".join(
                    [
                        'knowledge_root: "D:/Develop/Knowledge/AI-KB"',
                        "",
                        "index:",
                        '  manifest_dir: "D:/Develop/Knowledge/AI-KB/index/manifests"',
                        '  sqlite_dir: "D:/Develop/Knowledge/AI-KB/index/sqlite"',
                        '  vector_dir: "D:/Develop/Knowledge/AI-KB/index/vector"',
                        '  chunker_version: "markdown-aware-v1"',
                        '  embedding_provider: "dashscope"',
                        '  embedding_model: "text-embedding-v4"',
                        "  embedding_dimension: 1024",
                        '  embedding_api_base: "https://dashscope.aliyuncs.com/compatible-mode/v1"',
                        '  embedding_api_key_env: "DASHSCOPE_API_KEY"',
                        "  embedding_batch_size: 10",
                        '  embedding_fallback_provider: "local-token-v1"',
                        "",
                        "retrieval:",
                        "  top_k: 7",
                        "  require_source: true",
                        "  require_updated_at: true",
                        "  rerank_enabled: true",
                        "  vector_weight: 0.35",
                        "",
                        "collectors:",
                        "  enabled_sources: github,arxiv,hn,official",
                        "  official_rss: https://example.com/rss,https://docs.example.com/feed.xml",
                        "  collection_topics: ai application architecture,llm api streaming,rag evaluation",
                        "  default_limit: 6",
                        "  timeout_seconds: 12",
                        "  rate_limit_seconds: 0.5",
                        "  continue_on_failure: true",
                        "",
                        "notifications:",
                        "  email_enabled: true",
                        '  smtp_host: "smtp.example.com"',
                        "  smtp_port: 587",
                        '  smtp_username: "bot@example.com"',
                        '  smtp_password_env: "AI_KB_SMTP_PASSWORD"',
                        '  email_from: "bot@example.com"',
                        '  email_to: "owner@example.com,reviewer@example.com"',
                        "  use_tls: true",
                        "  dry_run: true",
                        "  summarizer_enabled: true",
                        '  summarizer_provider: "dashscope_chat"',
                        "  summarizer_timeout_seconds: 90",
                        "  summarizer_top_k: 3",
                        '  summarizer_model: "qwen-plus"',
                        '  summarizer_api_base: "https://dashscope.aliyuncs.com/compatible-mode/v1"',
                        '  summarizer_api_key_env: "DASHSCOPE_API_KEY"',
                        "",
                        "exclude_patterns:",
                        '  - ".git/**"',
                        '  - "**/.env"',
                    ]
                ),
                encoding="utf-8",
            )

            config = load_config(config_path)

            self.assertEqual(config.knowledge_root.as_posix(), "D:/Develop/Knowledge/AI-KB")
            self.assertEqual(config.index.chunker_version, "markdown-aware-v1")
            self.assertEqual(config.index.embedding_provider, "dashscope")
            self.assertEqual(config.index.embedding_model, "text-embedding-v4")
            self.assertEqual(config.index.embedding_dimension, 1024)
            self.assertEqual(config.index.embedding_api_base, "https://dashscope.aliyuncs.com/compatible-mode/v1")
            self.assertEqual(config.index.embedding_api_key_env, "DASHSCOPE_API_KEY")
            self.assertEqual(config.index.embedding_batch_size, 10)
            self.assertEqual(config.index.embedding_fallback_provider, "local-token-v1")
            self.assertEqual(config.retrieval.top_k, 7)
            self.assertTrue(config.retrieval.require_source)
            self.assertTrue(config.retrieval.rerank_enabled)
            self.assertEqual(config.retrieval.vector_weight, 0.35)
            self.assertEqual(config.collectors.enabled_sources, ("github", "arxiv", "hn", "official"))
            self.assertEqual(
                config.collectors.official_rss,
                ("https://example.com/rss", "https://docs.example.com/feed.xml"),
            )
            self.assertEqual(
                config.collectors.collection_topics,
                ("ai application architecture", "llm api streaming", "rag evaluation"),
            )
            self.assertEqual(config.collectors.default_limit, 6)
            self.assertEqual(config.collectors.timeout_seconds, 12)
            self.assertEqual(config.collectors.rate_limit_seconds, 0.5)
            self.assertTrue(config.notifications.email_enabled)
            self.assertEqual(config.notifications.smtp_host, "smtp.example.com")
            self.assertEqual(config.notifications.smtp_port, 587)
            self.assertEqual(config.notifications.smtp_username, "bot@example.com")
            self.assertEqual(config.notifications.smtp_password_env, "AI_KB_SMTP_PASSWORD")
            self.assertEqual(config.notifications.email_from, "bot@example.com")
            self.assertEqual(config.notifications.email_to, ("owner@example.com", "reviewer@example.com"))
            self.assertTrue(config.notifications.use_tls)
            self.assertTrue(config.notifications.dry_run)
            self.assertTrue(config.notifications.summarizer_enabled)
            self.assertEqual(config.notifications.summarizer_provider, "dashscope_chat")
            self.assertEqual(config.notifications.summarizer_timeout_seconds, 90)
            self.assertEqual(config.notifications.summarizer_top_k, 3)
            self.assertEqual(config.notifications.summarizer_fallback_provider, "none")
            self.assertEqual(config.notifications.summarizer_model, "qwen-plus")
            self.assertEqual(config.notifications.summarizer_api_base, "https://dashscope.aliyuncs.com/compatible-mode/v1")
            self.assertEqual(config.notifications.summarizer_api_key_env, "DASHSCOPE_API_KEY")
            self.assertEqual(config.exclude_patterns, (".git/**", "**/.env"))


if __name__ == "__main__":
    unittest.main()
