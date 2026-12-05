"""当前文件作用：验证 manifest JSON 落盘和命令行构建入口。"""

from __future__ import annotations

import json
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path

from ai_local_knowledge_base.cli import main
from ai_local_knowledge_base.storage.manifest import (
    build_manifest_records,
    load_manifest_records,
    save_manifest_records,
)


class ManifestCliTests(unittest.TestCase):
    def test_save_and_load_manifest_records(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            (root / "cards").mkdir(parents=True)
            card = root / "cards" / "fts-search.md"
            card.write_text("# FTS Search\n", encoding="utf-8")
            manifest_path = Path(temp_dir) / "manifest.json"

            records = build_manifest_records(
                [card],
                root,
                chunker_version="markdown-aware-v1",
                indexed_at="2026-04-30T00:00:00+08:00",
            )
            save_manifest_records(records, manifest_path, generated_at="2026-04-30T00:00:01+08:00")

            loaded = load_manifest_records(manifest_path)
            payload = json.loads(manifest_path.read_text(encoding="utf-8"))

            self.assertEqual(loaded, records)
            self.assertEqual(payload["schema_version"], "ai-local-kb-manifest-v2")
            self.assertEqual(payload["records"][0]["relative_path"], "cards/fts-search.md")
            self.assertNotIn("embedding_model", payload["records"][0])

    def test_cli_manifest_build_writes_manifest_json(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            (root / "cards").mkdir(parents=True)
            (root / "cards" / "mcp-server-design.md").write_text("# MCP Server Design\n", encoding="utf-8")
            manifest_path = Path(temp_dir) / "index" / "manifest.json"

            with redirect_stdout(StringIO()):
                exit_code = main(
                    [
                        "manifest",
                        "build",
                        "--knowledge-root",
                        str(root),
                        "--manifest-path",
                        str(manifest_path),
                        "--chunker-version",
                        "markdown-aware-v1",
                    ]
                )

            payload = json.loads(manifest_path.read_text(encoding="utf-8"))
            self.assertEqual(exit_code, 0)
            self.assertEqual(payload["record_count"], 1)
            self.assertEqual(payload["records"][0]["relative_path"], "cards/mcp-server-design.md")
            self.assertNotIn("embedding_model", payload["records"][0])


if __name__ == "__main__":
    unittest.main()
