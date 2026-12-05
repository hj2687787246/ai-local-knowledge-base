"""当前文件作用：从配置重建 manifest 和 SQLite/FTS 索引。"""

from __future__ import annotations

from ai_local_knowledge_base.cli import main


if __name__ == "__main__":
    raise SystemExit(main(["index", "rebuild", "--config", "configs/default.yaml"]))
