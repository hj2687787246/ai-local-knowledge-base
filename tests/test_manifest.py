"""当前文件作用：验证 Markdown manifest 扫描、敏感文件排除和 stale 检测。"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from ai_local_knowledge_base.storage.manifest import (
    build_manifest_records,
    detect_stale_records,
    scan_markdown_files,
)


class ManifestTests(unittest.TestCase):
    def test_scan_markdown_files_excludes_sensitive_and_build_outputs(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            (root / "cards").mkdir(parents=True)
            (root / "node_modules" / "pkg").mkdir(parents=True)
            (root / "cards" / "hybrid-search.md").write_text("# Hybrid Search\n", encoding="utf-8")
            (root / "cards" / "local-credential.md").write_text("secret", encoding="utf-8")
            (root / ".env").write_text("TOKEN=real", encoding="utf-8")
            (root / "node_modules" / "pkg" / "README.md").write_text("ignore", encoding="utf-8")

            files = scan_markdown_files(root)

            self.assertEqual([path.relative_to(root).as_posix() for path in files], ["cards/hybrid-search.md"])

    def test_detect_stale_records_after_markdown_changes(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            (root / "cards").mkdir(parents=True)
            card = root / "cards" / "hybrid-search.md"
            card.write_text("# Hybrid Search\nfirst version\n", encoding="utf-8")

            records = build_manifest_records(
                [card],
                root,
                chunker_version="markdown-aware-v1",
                embedding_model="local-test",
            )
            card.write_text("# Hybrid Search\nsecond version\n", encoding="utf-8")

            stale_records = detect_stale_records(records, root)

            self.assertEqual(stale_records[0].relative_path, "cards/hybrid-search.md")
            self.assertEqual(stale_records[0].index_status, "stale")


if __name__ == "__main__":
    unittest.main()
