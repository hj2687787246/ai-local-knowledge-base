"""当前文件作用：验证配置文件加载和路径解析。"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from ai_local_knowledge_base.config import load_config


class ConfigTests(unittest.TestCase):
    def test_default_config_enables_real_official_sources(self) -> None:
        config = load_config(Path("configs/default.yaml"))

        self.assertFalse(hasattr(config.index, "vector_dir"))
        self.assertEqual(config.retrieval.context_k, 20)
        self.assertIn("official", config.collectors.enabled_sources)
        self.assertGreaterEqual(len(config.collectors.official_rss), 4)
        self.assertIn("https://www.langchain.com/blog/rss.xml", config.collectors.official_rss)
        self.assertIn("https://huggingface.co/blog/feed.xml", config.collectors.official_rss)
        self.assertIn("https://github.blog/changelog/feed/", config.collectors.official_rss)
        self.assertIn("https://developers.googleblog.com/feeds/posts/default", config.collectors.official_rss)

    def test_notification_summarizer_defaults_to_xiaomi_mimo_when_enabled(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            config_path = Path(temp_dir) / "default.yaml"
            config_path.write_text(
                "\n".join(
                    [
                        f'knowledge_root: "{root.as_posix()}"',
                        "",
                        "index:",
                        f'  manifest_dir: "{(root / "index" / "manifests").as_posix()}"',
                        f'  sqlite_dir: "{(root / "index" / "sqlite").as_posix()}"',
                        '  chunker_version: "markdown-aware-v1"',
                        "",
                        "retrieval:",
                        "  top_k: 5",
                        "  context_k: 20",
                        "",
                        "collectors:",
                        "  enabled_sources: github",
                        "",
                        "notifications:",
                        "  email_enabled: true",
                        "  summarizer_enabled: true",
                    ]
                ),
                encoding="utf-8",
            )

            config = load_config(config_path)

            self.assertEqual(config.notifications.summarizer_provider, "xiaomi_mimo_chat")
            self.assertEqual(config.notifications.summarizer_model, "mimo-v2.5-pro")
            self.assertEqual(config.notifications.summarizer_api_base, "https://token-plan-cn.xiaomimimo.com/v1")
            self.assertEqual(config.notifications.summarizer_api_key_env, "MIMO_API_KEY")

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
                        '  chunker_version: "markdown-aware-v1"',
                        "",
                        "retrieval:",
                        "  top_k: 7",
                        "  context_k: 32",
                        "  require_source: true",
                        "  require_updated_at: true",
                        "  rerank_enabled: true",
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
                        '  summarizer_provider: "xiaomi_mimo_chat"',
                        "  summarizer_timeout_seconds: 90",
                        "  summarizer_top_k: 3",
                        '  summarizer_model: "mimo-v2.5-pro"',
                        '  summarizer_api_base: "https://token-plan-cn.xiaomimimo.com/v1"',
                        '  summarizer_api_key_env: "MIMO_API_KEY"',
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
            self.assertFalse(hasattr(config.index, "vector_dir"))
            self.assertFalse(hasattr(config.index, "embedding_model"))
            self.assertEqual(config.retrieval.top_k, 7)
            self.assertEqual(config.retrieval.context_k, 32)
            self.assertTrue(config.retrieval.require_source)
            self.assertTrue(config.retrieval.rerank_enabled)
            self.assertFalse(hasattr(config.retrieval, "vector_weight"))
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
            self.assertEqual(config.notifications.summarizer_provider, "xiaomi_mimo_chat")
            self.assertEqual(config.notifications.summarizer_timeout_seconds, 90)
            self.assertEqual(config.notifications.summarizer_top_k, 3)
            self.assertEqual(config.notifications.summarizer_fallback_provider, "none")
            self.assertEqual(config.notifications.summarizer_model, "mimo-v2.5-pro")
            self.assertEqual(config.notifications.summarizer_api_base, "https://token-plan-cn.xiaomimimo.com/v1")
            self.assertEqual(config.notifications.summarizer_api_key_env, "MIMO_API_KEY")
            self.assertEqual(config.exclude_patterns, (".git/**", "**/.env"))


if __name__ == "__main__":
    unittest.main()
