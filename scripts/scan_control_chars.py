"""当前文件作用：扫描知识库 Markdown 中的异常控制字符。"""

from __future__ import annotations

import argparse
import json

from ai_local_knowledge_base.storage.text_safety import find_control_characters


def run() -> int:
    """运行控制字符扫描。

    :return: 发现问题时返回 1，否则返回 0。
    """

    parser = argparse.ArgumentParser()
    parser.add_argument("--knowledge-root", required=True)
    args = parser.parse_args()

    findings = find_control_characters(args.knowledge_root)
    print(json.dumps({"finding_count": len(findings), "findings": findings}, ensure_ascii=False, indent=2))
    return 1 if findings else 0


if __name__ == "__main__":
    raise SystemExit(run())
