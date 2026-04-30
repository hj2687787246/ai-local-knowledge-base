"""当前文件作用：把日报 sources JSON 升级为候选知识卡片。"""

from __future__ import annotations

import argparse

from ai_local_knowledge_base.cli import main
from ai_local_knowledge_base.config import load_config


def run() -> int:
    """运行候选卡片生成脚本。

    :return: 进程退出码。
    """

    parser = argparse.ArgumentParser()
    parser.add_argument("--config", default="configs/default.yaml")
    parser.add_argument("--topic", required=True)
    parser.add_argument("--sources-path", required=True)
    args = parser.parse_args()

    config = load_config(args.config)
    return main(
        [
            "promote",
            "daily-to-cards",
            "--knowledge-root",
            str(config.knowledge_root),
            "--sources-path",
            args.sources_path,
            "--topic",
            args.topic,
        ]
    )


if __name__ == "__main__":
    raise SystemExit(run())

