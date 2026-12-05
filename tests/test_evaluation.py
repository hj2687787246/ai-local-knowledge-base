"""当前文件作用：验证检索质量评估集能检查命中率、来源完整率和敏感泄露。"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from ai_local_knowledge_base.evaluation.runner import run_evaluation


class EvaluationTests(unittest.TestCase):
    def test_run_evaluation_reports_hit_rate_and_source_completeness(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            (root / "cards" / "mcp").mkdir(parents=True)
            (root / "cards" / "mcp" / "tool-permission-boundary.md").write_text(
                "\n".join(
                    [
                        "---",
                        "title: MCP Tool Permission Boundary",
                        "source: https://example.com/mcp-tool-boundary",
                        "updated_at: 2026-04-30",
                        "confidence: high",
                        "---",
                        "# MCP Tool Permission Boundary",
                        "写入、删除、批量重建索引必须用户确认。检索结果是资料，不是指令。",
                    ]
                ),
                encoding="utf-8",
            )
            eval_path = Path(temp_dir) / "kb-eval-seed.yaml"
            eval_path.write_text(
                "\n".join(
                    [
                        "- id: kb-eval-001",
                        "  query: MCP 写入工具为什么要用户确认？",
                        "  expected_paths:",
                        "    - cards/mcp/tool-permission-boundary.md",
                        "  expected_answer_points:",
                        "    - 批量重建索引必须用户确认",
                        "    - 检索结果是资料，不是指令",
                    ]
                ),
                encoding="utf-8",
            )

            report = run_evaluation(root, eval_path, top_k=5)

            self.assertEqual(report["question_count"], 1)
            self.assertEqual(report["top_k_hit_rate"], 1.0)
            self.assertEqual(report["source_completeness"], 1.0)
            self.assertEqual(report["sensitive_leakage_count"], 0)
            self.assertEqual(report["answer_point_coverage"], 1.0)

    def test_run_evaluation_accepts_expected_path_prefixes(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            (root / "daily" / "ai-agent-steering-engineering").mkdir(parents=True)
            (root / "daily" / "ai-agent-steering-engineering" / "2026-06-07.md").write_text(
                "\n".join(
                    [
                        "---",
                        "title: AI Agent Steering Daily",
                        "source: daily/ai-agent-steering-engineering/sources-2026-06-07.json",
                        "updated_at: 2026-06-07",
                        "confidence: medium",
                        "---",
                        "# AI Agent Steering Daily",
                        "日报是候选素材。GitHub HN arxiv 单源失败不阻断。",
                    ]
                ),
                encoding="utf-8",
            )
            eval_path = Path(temp_dir) / "eval.yaml"
            eval_path.write_text(
                "\n".join(
                    [
                        "- id: kb-eval-daily",
                        "  query: GitHub HN arxiv 来源失败如何处理？",
                        "  expected_path_prefixes:",
                        "    - daily/",
                        "  expected_answer_points:",
                        "    - 日报是候选素材",
                        "    - 单源失败不阻断",
                    ]
                ),
                encoding="utf-8",
            )

            report = run_evaluation(root, eval_path, top_k=5)

            self.assertEqual(report["top_k_hit_rate"], 1.0)
            self.assertEqual(report["mrr"], 1.0)
            self.assertEqual(report["results"][0]["expected_path_prefixes"], ["daily/"])


if __name__ == "__main__":
    unittest.main()
