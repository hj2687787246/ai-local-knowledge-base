"""当前文件作用：验证知识库 Markdown 控制字符扫描。"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from ai_local_knowledge_base.storage.text_safety import find_control_characters


class TextSafetyTests(unittest.TestCase):
    def test_find_control_characters_reports_markdown_locations(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            root.mkdir()
            (root / "bad.md").write_text("ok\u000bbroken\n", encoding="utf-8")

            findings = find_control_characters(root)

            self.assertEqual(findings[0]["relative_path"], "bad.md")
            self.assertEqual(findings[0]["line"], 1)
            self.assertEqual(findings[0]["codepoint"], "U+000B")


if __name__ == "__main__":
    unittest.main()
