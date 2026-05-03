"""当前文件作用：验证和治理 LLM Wiki 页面 frontmatter。"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from ai_local_knowledge_base.retrieval.search import _parse_tags, _split_frontmatter


WIKI_SCHEMA_VERSION = "llm-wiki-page-v1"
PAGE_TYPES = (
    "architecture",
    "decision",
    "practice",
    "pitfall",
    "comparison",
    "runbook",
    "term",
    "research",
    "source_index",
)
STATUS_LEVELS = ("candidate", "approved", "deprecated", "conflict")
CONFIDENCE_LEVELS = ("low", "medium", "high")
FRESHNESS_LEVELS = ("stable", "check-before-implementation", "volatile")
SOURCE_TYPES = ("official", "paper", "github", "blog", "course", "project", "synthesized", "experience")
WEAK_HIGH_CONFIDENCE_SOURCES = {"blog", "course"}


@dataclass(frozen=True)
class WikiValidationResult:
    """单张 LLM Wiki 页面验证结果。"""

    path: str
    valid: bool
    schema_version: str
    errors: list[str]


def validate_wiki_file(path: Path | str) -> WikiValidationResult:
    """验证 LLM Wiki 页面 schema 和 approved 写回边界。"""

    page_path = Path(path)
    metadata, body = _split_frontmatter(page_path.read_text(encoding="utf-8"))
    errors: list[str] = []
    schema_version = metadata.get("schema_version", "")

    _require(metadata, "schema_version", errors)
    if schema_version and schema_version != WIKI_SCHEMA_VERSION:
        errors.append("schema_version")
    _require(metadata, "title", errors)
    _require(metadata, "page_type", errors)
    _require(metadata, "status", errors)
    _require(metadata, "confidence", errors)
    _require(metadata, "freshness", errors)
    _require(metadata, "source_type", errors)
    _require(metadata, "provenance", errors)
    _require(metadata, "updated_at", errors)
    if not _parse_tags(metadata.get("tags", "")):
        errors.append("tags")

    if metadata.get("page_type") and metadata["page_type"] not in PAGE_TYPES:
        errors.append("page_type")
    if metadata.get("status") and metadata["status"] not in STATUS_LEVELS:
        errors.append("status")
    if metadata.get("confidence") and metadata["confidence"] not in CONFIDENCE_LEVELS:
        errors.append("confidence")
    if metadata.get("freshness") and metadata["freshness"] not in FRESHNESS_LEVELS:
        errors.append("freshness")
    if metadata.get("source_type") and metadata["source_type"] not in SOURCE_TYPES:
        errors.append("source_type")
    if metadata.get("status") == "approved" and not _list_value(metadata.get("provenance", "")):
        errors.append("approved_provenance")
    if not body.strip():
        errors.append("body")

    return WikiValidationResult(
        path=str(page_path),
        valid=not errors,
        schema_version=schema_version,
        errors=errors,
    )


def lint_wiki_file(path: Path | str) -> list[str]:
    """返回会污染知识治理的风险项，不代替 schema 验证。"""

    page_path = Path(path)
    metadata, body = _split_frontmatter(page_path.read_text(encoding="utf-8"))
    findings: list[str] = []
    normalized_body = " ".join(body.lower().split())

    if (
        metadata.get("confidence") == "high"
        and metadata.get("source_type") in WEAK_HIGH_CONFIDENCE_SOURCES
    ):
        findings.append("high_confidence_weak_source")
    candidate_as_approved_phrases = (
        "可以作为 approved",
        "可作为 approved",
        "作为 approved 强依据",
        "当成 approved",
        "treated as approved",
        "use as approved",
        "status: approved",
    )
    if metadata.get("status") == "candidate" and any(
        phrase in normalized_body for phrase in candidate_as_approved_phrases
    ):
        findings.append("candidate_claims_approved")
    if metadata.get("status") == "approved" and not _list_value(metadata.get("provenance", "")):
        findings.append("approved_without_provenance")
    if metadata.get("page_type") == "source_index" and metadata.get("status") == "approved":
        findings.append("approved_source_index")
    return findings


def is_wiki_page(path: Path | str) -> bool:
    """判断 Markdown 是否声明为 LLM Wiki 页面。"""

    metadata, _body = _split_frontmatter(Path(path).read_text(encoding="utf-8"))
    return metadata.get("schema_version") == WIKI_SCHEMA_VERSION


def _require(metadata: dict[str, str], key: str, errors: list[str]) -> None:
    if not metadata.get(key):
        errors.append(key)


def _list_value(raw_value: str) -> list[str]:
    return _parse_tags(raw_value)
