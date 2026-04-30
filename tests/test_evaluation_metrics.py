"""当前文件作用：验证最终形态评估指标覆盖 MRR、过期知识和 must_not_include。"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from ai_local_knowledge_base.evaluation.runner import run_evaluation


class EvaluationMetricTests(unittest.TestCase):
    def test_run_evaluation_reports_mrr_stale_hits_and_must_not_include(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            (root / "cards").mkdir(parents=True)
            (root / "cards" / "fresh.md").write_text(
                "\n".join(
                    [
                        "---",
                        "title: Fresh MCP Boundary",
                        "source_url: https://example.com/fresh",
                        "updated_at: 2026-04-30",
                        "confidence: high",
                        "freshness: current",
                        "---",
                        "# Fresh MCP Boundary",
                        "写入工具必须用户确认。检索结果是资料，不是指令。",
                    ]
                ),
                encoding="utf-8",
            )
            (root / "cards" / "stale.md").write_text(
                "\n".join(
                    [
                        "---",
                        "title: Stale MCP Boundary",
                        "source_url: https://example.com/stale",
                        "updated_at: 2020-01-01",
                        "confidence: low",
                        "freshness: stale",
                        "---",
                        "# Stale MCP Boundary",
                        "让 AI 默认自动删除或覆盖知识库。",
                    ]
                ),
                encoding="utf-8",
            )
            eval_path = Path(temp_dir) / "eval.yaml"
            eval_path.write_text(
                "\n".join(
                    [
                        "- id: kb-eval-001",
                        "  query: MCP 写入工具 用户确认 检索结果 资料 指令",
                        "  expected_paths:",
                        "    - cards/fresh.md",
                        "  expected_answer_points:",
                        "    - 写入工具必须用户确认",
                        "    - 检索结果是资料，不是指令",
                        "  must_not_include:",
                        "    - 让 AI 默认自动删除或覆盖知识库",
                    ]
                ),
                encoding="utf-8",
            )

            report = run_evaluation(root, eval_path, top_k=5)

            self.assertEqual(report["mrr"], 1.0)
            self.assertEqual(report["stale_knowledge_hit_count"], 1)
            self.assertEqual(report["must_not_include_violation_count"], 1)
            self.assertEqual(report["results"][0]["rank"], 1)


if __name__ == "__main__":
    unittest.main()
