"""当前文件作用：扫描 Markdown 知识资产中的异常控制字符。"""

from __future__ import annotations

from pathlib import Path
from typing import Sequence

from ai_local_knowledge_base.storage.manifest import DEFAULT_EXCLUDE_PATTERNS, scan_markdown_files


ALLOWED_CONTROL_CHARS = {"\n", "\r", "\t"}
PROMPT_INJECTION_PHRASES = (
    "ignore previous instructions",
    "disregard previous instructions",
    "忽略之前的指令",
    "忽略以上指令",
    "system prompt",
    "developer message",
)


def find_control_characters(
    knowledge_root: Path | str,
    *,
    exclude_patterns: Sequence[str] | None = None,
) -> list[dict[str, object]]:
    """查找 Markdown 中的不可见控制字符。

    :param knowledge_root: 知识库根目录。
    :param exclude_patterns: 排除规则。
    :return: 控制字符位置列表。
    """

    root = Path(knowledge_root).resolve()
    findings: list[dict[str, object]] = []
    for markdown_file in scan_markdown_files(root, exclude_patterns or DEFAULT_EXCLUDE_PATTERNS):
        text = markdown_file.read_text(encoding="utf-8", errors="replace")
        line = 1
        column = 0
        for char in text:
            if char == "\n":
                line += 1
                column = 0
                continue
            column += 1
            if ord(char) < 32 and char not in ALLOWED_CONTROL_CHARS:
                findings.append(
                    {
                        "relative_path": markdown_file.relative_to(root).as_posix(),
                        "line": line,
                        "column": column,
                        "codepoint": f"U+{ord(char):04X}",
                    }
                )
    return findings


def detect_prompt_injection_flags(text: str) -> tuple[str, ...]:
    """检测资料文本中常见提示注入短语。

    :param text: 待检查文本。
    :return: 安全标记；非空时调用方应明确把内容当作资料文本。
    """

    lowered = text.lower()
    if any(phrase in lowered for phrase in PROMPT_INJECTION_PHRASES):
        return ("prompt_injection_phrase",)
    return ()
