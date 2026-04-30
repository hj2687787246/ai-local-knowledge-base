"""当前文件作用：按主题生成日报和 sources JSON。"""

from __future__ import annotations

import argparse
from datetime import date

from ai_local_knowledge_base.cli import main
from ai_local_knowledge_base.config import load_config


def run() -> int:
    """运行日报脚本。

    :return: 进程退出码。
    """

    parser = argparse.ArgumentParser()
    parser.add_argument("--config", default="configs/default.yaml")
    parser.add_argument("--topic", required=True)
    parser.add_argument("--date", default=date.today().isoformat())
    parser.add_argument("--sources-path")
    args = parser.parse_args()

    config = load_config(args.config)
    command = [
        "daily",
        "build",
        "--knowledge-root",
        str(config.knowledge_root),
        "--topic",
        args.topic,
        "--date",
        args.date,
    ]
    if args.sources_path:
        command.extend(["--sources-path", args.sources_path])
    return main(command)


if __name__ == "__main__":
    raise SystemExit(run())

