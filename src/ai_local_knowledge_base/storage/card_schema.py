"""当前文件作用：验证知识卡片 frontmatter 是否满足来源审计和复用约束。"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from ai_local_knowledge_base.retrieval.search import _parse_tags, _split_frontmatter


CARD_SCHEMA_VERSION = "ai-local-kb-card-v1"
CONFIDENCE_LEVELS = ("low", "medium", "high")
FRESHNESS_LEVELS = ("current", "stable", "check-before-implementation", "stale", "unknown")
STATUS_LEVELS = ("draft", "candidate", "approved", "archived", "unknown")


@dataclass(frozen=True)
class CardValidationResult:
    """单张知识卡片验证结果。

    :param path: 被验证的文件路径。
    :param valid: 是否通过 schema 验证。
    :param schema_version: 卡片声明的 schema 版本。
    :param errors: 错误字段或约束说明。
    """

    path: str
    valid: bool
    schema_version: str
    errors: list[str]


def validate_card_file(path: Path | str) -> CardValidationResult:
    """验证单张 Markdown 知识卡片。

    :param path: Markdown 文件路径。
    :return: 验证结果；不抛出业务错误，便于批量扫描。
    """

    card_path = Path(path)
    metadata, body = _split_frontmatter(card_path.read_text(encoding="utf-8"))
    errors: list[str] = []
    schema_version = metadata.get("schema_version", "")

    _require(metadata, "schema_version", errors)
    if schema_version and schema_version != CARD_SCHEMA_VERSION:
        errors.append("schema_version")
    _require(metadata, "title", errors)
    _require(metadata, "updated_at", errors)
    _require(metadata, "confidence", errors)
    _require(metadata, "freshness", errors)
    _require(metadata, "source_type", errors)
    if not (metadata.get("source_url") or metadata.get("source")):
        errors.append("source_url/source")
    if not _parse_tags(metadata.get("tags", "")):
        errors.append("tags")
    if metadata.get("confidence") and metadata["confidence"] not in CONFIDENCE_LEVELS:
        errors.append("confidence")
    if metadata.get("freshness") and metadata["freshness"] not in FRESHNESS_LEVELS:
        errors.append("freshness")
    status = metadata.get("status", "unknown")
    if status not in STATUS_LEVELS:
        errors.append("status")
    if not body.strip():
        errors.append("body")

    return CardValidationResult(
        path=str(card_path),
        valid=not errors,
        schema_version=schema_version,
        errors=errors,
    )


def _require(metadata: dict[str, str], key: str, errors: list[str]) -> None:
    if not metadata.get(key):
        errors.append(key)
