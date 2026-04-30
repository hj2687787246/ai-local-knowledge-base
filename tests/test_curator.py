"""当前文件作用：验证日报来源能升级为候选知识卡片。"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from ai_local_knowledge_base.curators.cards import promote_sources_to_candidate_cards


class CuratorTests(unittest.TestCase):
    def test_promote_sources_to_candidate_cards_writes_frontmatter_cards(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            daily_dir = root / "daily" / "agent-rag"
            daily_dir.mkdir(parents=True)
            sources_path = daily_dir / "sources-2026-04-30.json"
            sources_path.write_text(
                """
{
  "topic": "agent rag",
  "date": "2026-04-30",
  "items": [
    {
      "title": "Agentic RAG Example",
      "url": "https://example.com/agentic-rag",
      "source_type": "github",
      "published_at": "2026-04-30",
      "fetched_at": "2026-04-30T09:00:00+08:00",
      "score": 0.88,
      "tags": ["agent", "rag"],
      "summary_zh": "展示了规划和检索组合。",
      "raw_path": ""
    }
  ]
}
""".strip(),
                encoding="utf-8",
            )

            card_paths = promote_sources_to_candidate_cards(root, sources_path, topic="agent rag")

            card_text = card_paths[0].read_text(encoding="utf-8")
            self.assertEqual(card_paths[0].relative_to(root).as_posix(), "cards/agent-rag/candidate-agentic-rag-example.md")
            self.assertIn("status: candidate", card_text)
            self.assertIn("source_url: https://example.com/agentic-rag", card_text)
            self.assertIn("## 适用场景", card_text)


if __name__ == "__main__":
    unittest.main()
