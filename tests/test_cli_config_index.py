"""当前文件作用：验证 CLI 能从配置重建 manifest 和 SQLite/FTS 索引。"""

from __future__ import annotations

import json
import sqlite3
import tempfile
import unittest
from contextlib import closing, redirect_stdout
from io import StringIO
from pathlib import Path

from ai_local_knowledge_base.cli import main


class CliConfigIndexTests(unittest.TestCase):
    def test_index_rebuild_uses_config_paths(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            workspace = Path(temp_dir)
            root = workspace / "AI-KB"
            (root / "cards").mkdir(parents=True)
            (root / "cards" / "fts.md").write_text("# FTS\nBM25 metadata rerank\n", encoding="utf-8")
            config = workspace / "config.yaml"
            config.write_text(
                "\n".join(
                    [
                        f'knowledge_root: "{root.as_posix()}"',
                        "index:",
                        f'  manifest_dir: "{(workspace / "index" / "manifests").as_posix()}"',
                        f'  sqlite_dir: "{(workspace / "index" / "sqlite").as_posix()}"',
                        '  chunker_version: "markdown-aware-v1"',
                        "retrieval:",
                        "  top_k: 5",
                        "  context_k: 20",
                        "  require_source: true",
                        "  require_updated_at: true",
                        "exclude_patterns:",
                        '  - ".git/**"',
                    ]
                ),
                encoding="utf-8",
            )

            with redirect_stdout(StringIO()) as stdout:
                exit_code = main(["index", "rebuild", "--config", str(config)])

            payload = json.loads(stdout.getvalue())
            manifest_path = workspace / "index" / "manifests" / "manifest.json"
            sqlite_path = workspace / "index" / "sqlite" / "kb.sqlite3"
            vector_path = workspace / "index" / "vector" / "vectors.json"
            with closing(sqlite3.connect(sqlite_path)) as conn:
                count = conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0]

            self.assertEqual(exit_code, 0)
            self.assertEqual(payload["document_count"], 1)
            self.assertNotIn("vector", payload)
            self.assertTrue(manifest_path.is_file())
            self.assertEqual(count, 1)
            self.assertFalse(vector_path.exists())


if __name__ == "__main__":
    unittest.main()
