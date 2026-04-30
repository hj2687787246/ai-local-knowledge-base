"""当前文件作用：运行本地知识库检索质量评估。"""

from __future__ import annotations

import argparse

from ai_local_knowledge_base.cli import main


def run() -> int:
    """运行评估脚本。

    :return: 进程退出码。
    """

    parser = argparse.ArgumentParser()
    parser.add_argument("--config", default="configs/default.yaml")
    parser.add_argument("--eval-path", default="eval/questions/kb-eval-seed.yaml")
    parser.add_argument("--report-path")
    parser.add_argument("--top-k", default="5")
    args = parser.parse_args()

    command = [
        "eval",
        "run",
        "--config",
        args.config,
        "--eval-path",
        args.eval_path,
        "--top-k",
        args.top_k,
    ]
    if args.report_path:
        command.extend(["--report-path", args.report_path])
    return main(command)


if __name__ == "__main__":
    raise SystemExit(run())

