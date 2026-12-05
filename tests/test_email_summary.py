"""当前文件作用：验证每日邮件摘要生成、dry-run 和 SMTP 密码来源。"""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from ai_local_knowledge_base.cli import main
from ai_local_knowledge_base.config import NotificationConfig
from ai_local_knowledge_base.notifications.email_summary import send_daily_email_summary


class EmailSummaryTests(unittest.TestCase):
    def test_daily_email_dry_run_writes_preview_without_smtp_password(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            sources_path = self._write_sources(Path(temp_dir))
            preview_path = Path(temp_dir) / "preview.eml"
            settings = NotificationConfig(
                email_enabled=True,
                smtp_host="smtp.example.com",
                smtp_port=587,
                smtp_username="bot@example.com",
                smtp_password_env="AI_KB_SMTP_PASSWORD",
                email_from="bot@example.com",
                email_to=("owner@example.com",),
                use_tls=True,
                dry_run=True,
            )

            with patch.dict(os.environ, {"AI_KB_SMTP_PASSWORD": "secret-password"}, clear=False):
                result = send_daily_email_summary(sources_path, settings, dry_run=True, preview_path=preview_path)

            preview_text = preview_path.read_text(encoding="utf-8")
            self.assertEqual(result["status"], "dry_run")
            self.assertIn("[AI-KB] agent rag 技术日报 2026-04-30", result["subject"])
            self.assertEqual(result["summarizer_status"], "disabled")
            self.assertIn("技术点", preview_text)
            self.assertIn("https://github.com/example/agent-rag", preview_text)
            self.assertNotIn("secret-password", preview_text)

    def test_daily_email_non_dry_run_requires_env_password(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            sources_path = self._write_sources(Path(temp_dir))
            settings = NotificationConfig(
                email_enabled=True,
                smtp_host="smtp.example.com",
                smtp_port=587,
                smtp_username="bot@example.com",
                smtp_password_env="AI_KB_SMTP_PASSWORD",
                email_from="bot@example.com",
                email_to=("owner@example.com",),
                use_tls=True,
                dry_run=False,
            )

            with patch.dict(os.environ, {}, clear=True):
                result = send_daily_email_summary(sources_path, settings, dry_run=False)

            self.assertEqual(result["status"], "blocked")
            self.assertIn("AI_KB_SMTP_PASSWORD", result["error"])

    def test_daily_email_uses_xiaomi_mimo_summary_when_enabled(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            sources_path = self._write_sources(Path(temp_dir))
            preview_path = Path(temp_dir) / "preview.eml"
            settings = NotificationConfig(
                email_enabled=True,
                smtp_host="smtp.example.com",
                smtp_port=587,
                smtp_username="bot@example.com",
                smtp_password_env="AI_KB_SMTP_PASSWORD",
                email_from="bot@example.com",
                email_to=("owner@example.com",),
                use_tls=True,
                dry_run=True,
                summarizer_enabled=True,
                summarizer_provider="xiaomi_mimo_chat",
                summarizer_timeout_seconds=30,
                summarizer_top_k=5,
                summarizer_model="mimo-v2.5-pro",
                summarizer_api_base="https://token-plan-cn.xiaomimimo.com/v1",
                summarizer_api_key_env="MIMO_API_KEY",
            )

            def fake_openai_compatible_chat(
                url: str,
                headers: dict[str, str],
                payload: dict[str, object],
                timeout: int,
            ) -> dict[str, object]:
                self.assertIn("/chat/completions", url)
                self.assertEqual(headers["Authorization"], "Bearer mimo-key")
                self.assertEqual(payload["model"], "mimo-v2.5-pro")
                return {
                    "choices": [
                        {
                            "message": {
                                "content": "1. 今日重点\n- 这是一份 MiMo 中文总结，说明 Agent RAG 的工程价值。\n"
                                "2. 技术点\n- 关注检索、工具调用和来源审计。\n"
                            }
                        }
                    ]
                }

            with patch.dict(os.environ, {"MIMO_API_KEY": "mimo-key"}, clear=False):
                with patch(
                    "ai_local_knowledge_base.notifications.email_summary._post_openai_compatible_chat_json",
                    fake_openai_compatible_chat,
                ):
                    result = send_daily_email_summary(sources_path, settings, dry_run=True, preview_path=preview_path)

            preview_text = preview_path.read_text(encoding="utf-8")
            self.assertEqual(result["summarizer_status"], "xiaomi_mimo_chat")
            self.assertIn("模型中文总结", preview_text)
            self.assertIn("这是一份 MiMo 中文总结", preview_text)
            self.assertNotIn("2. 今日结论", preview_text)
            self.assertIn("已自动沉淀为候选知识卡片", preview_text)
            self.assertIn("candidate-agent-rag-implementation.md", preview_text)
            self.assertIn("本地落盘位置", preview_text)
            self.assertIn(str(sources_path), preview_text)

    def test_daily_email_falls_back_to_rules_when_model_summary_fails(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            sources_path = self._write_sources(Path(temp_dir))
            preview_path = Path(temp_dir) / "preview.eml"
            settings = NotificationConfig(
                email_enabled=True,
                smtp_host="smtp.example.com",
                smtp_port=587,
                smtp_username="bot@example.com",
                smtp_password_env="AI_KB_SMTP_PASSWORD",
                email_from="bot@example.com",
                email_to=("owner@example.com",),
                use_tls=True,
                dry_run=True,
                summarizer_enabled=True,
                summarizer_provider="xiaomi_mimo_chat",
                summarizer_timeout_seconds=1,
                summarizer_top_k=5,
                summarizer_model="mimo-v2.5-pro",
                summarizer_api_base="https://token-plan-cn.xiaomimimo.com/v1",
                summarizer_api_key_env="MIMO_API_KEY",
            )

            def fake_openai_compatible_chat(
                url: str,
                headers: dict[str, str],
                payload: dict[str, object],
                timeout: int,
            ) -> dict[str, object]:
                raise RuntimeError("mimo_unavailable")

            with patch.dict(os.environ, {"MIMO_API_KEY": "mimo-key"}, clear=False):
                with patch(
                    "ai_local_knowledge_base.notifications.email_summary._post_openai_compatible_chat_json",
                    fake_openai_compatible_chat,
                ):
                    result = send_daily_email_summary(sources_path, settings, dry_run=True, preview_path=preview_path)

            preview_text = preview_path.read_text(encoding="utf-8")
            self.assertTrue(str(result["summarizer_status"]).startswith("xiaomi_mimo_chat_error:RuntimeError"))
            self.assertIn("模型中文总结暂不可用", preview_text)
            self.assertIn("今日结论", preview_text)

    def test_daily_email_uses_explicit_card_paths_for_multi_topic_digest(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            sources_dir = root / "daily" / "ai-app-development"
            sources_dir.mkdir(parents=True)
            sources_path = sources_dir / "sources-2026-04-30.json"
            explicit_card = root / "cards" / "llm-api" / "candidate-streaming.md"
            sources_path.write_text(
                json.dumps(
                    {
                        "topic": "AI 应用开发",
                        "date": "2026-04-30",
                        "items": [
                            {
                                "title": "Streaming Response",
                                "url": "https://example.com/streaming",
                                "source_type": "official",
                                "published_at": "2026-04-30",
                                "fetched_at": "2026-04-30T09:00:00+08:00",
                                "score": 0.9,
                                "popularity_score": 0.7,
                                "popularity_signals": {},
                                "tags": ["llm-api", "sse"],
                                "summary_zh": "介绍 SSE 流式输出。",
                            }
                        ],
                        "card_paths": [str(explicit_card)],
                        "failed_sources": [],
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            preview_path = Path(temp_dir) / "preview.eml"
            settings = NotificationConfig(
                email_enabled=True,
                smtp_host="smtp.example.com",
                smtp_port=587,
                smtp_username="bot@example.com",
                smtp_password_env="AI_KB_SMTP_PASSWORD",
                email_from="bot@example.com",
                email_to=("owner@example.com",),
                use_tls=True,
                dry_run=True,
            )

            send_daily_email_summary(sources_path, settings, dry_run=True, preview_path=preview_path)

            preview_text = preview_path.read_text(encoding="utf-8")
            self.assertIn(str(explicit_card), preview_text)
            self.assertNotIn("cards\\ai-app-development\\candidate-streaming-response.md", preview_text)

    def test_daily_email_shows_coverage_and_topic_top_items(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            sources_dir = root / "daily" / "ai-app-development"
            sources_dir.mkdir(parents=True)
            sources_path = sources_dir / "sources-2026-05-04.json"
            items = [
                self._source_item("Prompt Runtime 1", "prompt-runtime", 0.91),
                self._source_item("Prompt Runtime 2", "prompt-runtime", 0.90),
                self._source_item("Prompt Runtime 3", "prompt-runtime", 0.89),
                self._source_item("Prompt Runtime 4", "prompt-runtime", 0.88),
                self._source_item("RAG Evaluation 1", "rag-evaluation", 0.87),
                self._source_item("RAG Evaluation 2", "rag-evaluation", 0.86),
                self._source_item("RAG Evaluation 3", "rag-evaluation", 0.85),
                self._source_item("RAG Evaluation 4", "rag-evaluation", 0.84),
            ]
            sources_path.write_text(
                json.dumps(
                    {
                        "topic": "AI 应用开发",
                        "date": "2026-05-04",
                        "items": items,
                        "topic_runs": [
                            {"topic": "prompt-runtime", "status": "success"},
                            {"topic": "rag-evaluation", "status": "success"},
                        ],
                        "card_paths": [str(root / "cards" / f"candidate-{index}.md") for index in range(8)],
                        "failed_sources": [],
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            preview_path = Path(temp_dir) / "preview.eml"
            settings = NotificationConfig(
                email_enabled=True,
                smtp_host="smtp.example.com",
                smtp_port=587,
                smtp_username="bot@example.com",
                smtp_password_env="AI_KB_SMTP_PASSWORD",
                email_from="bot@example.com",
                email_to=("owner@example.com",),
                use_tls=True,
                dry_run=True,
            )

            send_daily_email_summary(sources_path, settings, dry_run=True, preview_path=preview_path)

            preview_text = preview_path.read_text(encoding="utf-8")
            self.assertIn("今日覆盖总览", preview_text)
            self.assertIn("覆盖 2 个主题、8 条来源", preview_text)
            self.assertIn("已自动沉淀 8 张候选知识卡片", preview_text)
            self.assertIn("完整 sources JSON", preview_text)
            self.assertIn(str(sources_path), preview_text)
            self.assertIn("各主题 Top 3", preview_text)
            self.assertIn("prompt-runtime（4 条）", preview_text)
            self.assertIn("Prompt Runtime 1", preview_text)
            self.assertIn("Prompt Runtime 2", preview_text)
            self.assertIn("Prompt Runtime 3", preview_text)
            self.assertIn("rag-evaluation（4 条）", preview_text)
            self.assertIn("RAG Evaluation 1", preview_text)
            self.assertIn("RAG Evaluation 2", preview_text)
            self.assertIn("RAG Evaluation 3", preview_text)

    def test_notify_daily_email_cli_dry_run(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            sources_path = self._write_sources(Path(temp_dir))
            config_path = Path(temp_dir) / "config.yaml"
            preview_path = Path(temp_dir) / "preview.eml"
            config_path.write_text(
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
                        "",
                        "collectors:",
                        "  enabled_sources: github",
                        "",
                        "notifications:",
                        "  email_enabled: true",
                        '  smtp_host: "smtp.example.com"',
                        "  smtp_port: 587",
                        '  smtp_username: "bot@example.com"',
                        '  smtp_password_env: "AI_KB_SMTP_PASSWORD"',
                        '  email_from: "bot@example.com"',
                        '  email_to: "owner@example.com"',
                        "  use_tls: true",
                        "  dry_run: true",
                    ]
                ),
                encoding="utf-8",
            )

            with redirect_stdout(StringIO()) as stdout:
                exit_code = main(
                    [
                        "notify",
                        "daily-email",
                        "--config",
                        str(config_path),
                        "--sources-path",
                        str(sources_path),
                        "--dry-run",
                        "--preview-path",
                        str(preview_path),
                    ]
                )

            payload = json.loads(stdout.getvalue())
            self.assertEqual(exit_code, 0)
            self.assertEqual(payload["status"], "dry_run")
            self.assertTrue(preview_path.is_file())

    def _write_sources(self, directory: Path) -> Path:
        sources_path = directory / "sources-2026-04-30.json"
        sources_path.write_text(
            json.dumps(
                {
                    "topic": "agent rag",
                    "date": "2026-04-30",
                    "items": [
                        {
                            "title": "Agent RAG Implementation",
                            "url": "https://github.com/example/agent-rag",
                            "source_type": "github",
                            "published_at": "2026-04-30",
                            "fetched_at": "2026-04-30T09:00:00+08:00",
                            "score": 0.9,
                            "popularity_score": 0.8,
                            "popularity_signals": {"stars": 900, "forks": 30},
                            "tags": ["agent", "rag"],
                            "summary_zh": "包含可借鉴的 agentic RAG 工程结构。",
                            "raw_path": "",
                        }
                    ],
                    "failed_sources": [{"source": "hn", "error": "timeout"}],
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        return sources_path

    def _source_item(self, title: str, topic: str, score: float) -> dict[str, object]:
        return {
            "title": title,
            "url": f"https://example.com/{title.lower().replace(' ', '-')}",
            "source_type": "blog",
            "published_at": "2026-05-04",
            "fetched_at": "2026-05-04T09:00:00+08:00",
            "score": score,
            "final_score": score,
            "popularity_score": score,
            "popularity_signals": {},
            "tags": [topic],
            "topic": topic,
            "summary_zh": f"{title} 的摘要。",
            "raw_path": "",
        }


if __name__ == "__main__":
    unittest.main()
