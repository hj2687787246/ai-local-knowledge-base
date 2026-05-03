"""当前文件作用：审计知识资产的新鲜度，识别可能误导编码的过期资料。"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from ai_local_knowledge_base.retrieval.search import _parse_tags, _split_frontmatter
from ai_local_knowledge_base.storage.manifest import DEFAULT_EXCLUDE_PATTERNS, scan_markdown_files


HIGH_CHANGE_TERMS = (
    "openai",
    "dashscope",
    "qwen",
    "千问",
    "langchain",
    "langgraph",
    "mcp",
    "model context protocol",
    "function calling",
    "tool calling",
    "structured output",
    "streaming",
    "sse",
    "websocket",
    "llm api",
    "api",
    "sdk",
)
CURRENT_MAX_AGE_DAYS = 90
CURRENT_REFRESH_DAYS = 60
STABLE_HIGH_CHANGE_REVIEW_DAYS = 180


@dataclass(frozen=True)
class FreshnessFinding:
    """单条新鲜度审计发现。"""

    path: str
    severity: str
    code: str
    message: str
    updated_at: str
    age_days: int | None
    freshness: str
    confidence: str
    status: str
    source_type: str


@dataclass(frozen=True)
class KnowledgeAsset:
    """被审计的单个知识资产。"""

    path: str
    metadata: dict[str, str]
    age_days: int | None
    high_change: bool


@dataclass(frozen=True)
class RefreshCandidate:
    """需要刷新来源或重新核对的知识资产。"""

    path: str
    reason: str
    priority: str
    updated_at: str
    age_days: int | None
    source: str
    freshness: str
    confidence: str
    status: str


def build_freshness_audit(
    knowledge_root: Path | str,
    *,
    now: str | None = None,
    exclude_patterns: tuple[str, ...] = DEFAULT_EXCLUDE_PATTERNS,
) -> dict[str, Any]:
    """扫描知识资产并返回新鲜度治理报告。

    :param knowledge_root: Markdown 知识库根目录。
    :param now: 可选 ISO 日期或时间，便于测试固定时间。
    :param exclude_patterns: 扫描排除规则。
    :return: 结构化审计报告。
    """

    root = Path(knowledge_root).resolve()
    today = _parse_today(now)
    assets: list[KnowledgeAsset] = []

    for path in scan_markdown_files(root, exclude_patterns):
        metadata, body = _split_frontmatter(path.read_text(encoding="utf-8"))
        if not metadata:
            continue
        if not _is_knowledge_asset(path, root, metadata):
            continue

        relative_path = path.relative_to(root).as_posix()
        updated_at = metadata.get("updated_at", "")
        age_days = _age_days(updated_at, today)
        high_change = _is_high_change(relative_path, metadata, body)
        assets.append(
            KnowledgeAsset(
                path=relative_path,
                metadata=metadata,
                age_days=age_days,
                high_change=high_change,
            )
        )

    known_paths = {asset.path for asset in assets}
    findings: list[FreshnessFinding] = []
    refresh_candidates: list[RefreshCandidate] = []
    for asset in assets:
        metadata = asset.metadata
        updated_at = metadata.get("updated_at", "")
        freshness = metadata.get("freshness", "unknown")
        confidence = metadata.get("confidence", "unknown")
        status = metadata.get("status", "unknown")
        source_type = metadata.get("source_type", "unknown")
        finding = _finding_for_asset(
            relative_path=asset.path,
            updated_at=updated_at,
            age_days=asset.age_days,
            freshness=freshness,
            confidence=confidence,
            status=status,
            source_type=source_type,
            high_change=asset.high_change,
        )
        if finding is not None:
            findings.append(finding)
        findings.extend(_governance_findings(asset, known_paths))
        refresh_candidate = _refresh_candidate_for_asset(asset)
        if refresh_candidate is not None:
            refresh_candidates.append(refresh_candidate)

    blocking = [finding for finding in findings if finding.severity == "blocking"]
    warnings = [finding for finding in findings if finding.severity == "warning"]
    sorted_refresh_candidates = sorted(
        refresh_candidates,
        key=lambda candidate: (
            0 if candidate.priority == "high" else 1,
            -(candidate.age_days or 0),
            candidate.path,
        ),
    )
    return {
        "status": "ok" if not blocking else "fail",
        "checked_count": len(assets),
        "high_change_count": sum(1 for asset in assets if asset.high_change),
        "blocking_count": len(blocking),
        "warning_count": len(warnings),
        "refresh_candidate_count": len(sorted_refresh_candidates),
        "refresh_candidates": [_refresh_candidate_payload(candidate) for candidate in sorted_refresh_candidates[:50]],
        "findings": [_finding_payload(finding) for finding in findings],
    }


def _finding_for_asset(
    *,
    relative_path: str,
    updated_at: str,
    age_days: int | None,
    freshness: str,
    confidence: str,
    status: str,
    source_type: str,
    high_change: bool,
) -> FreshnessFinding | None:
    if freshness == "stale" and status == "approved":
        return _finding(
            relative_path,
            "blocking",
            "approved_stale_knowledge",
            "approved 知识不能保持 freshness=stale。",
            updated_at,
            age_days,
            freshness,
            confidence,
            status,
            source_type,
        )
    if freshness == "stale" and confidence == "high":
        return _finding(
            relative_path,
            "blocking",
            "high_confidence_stale_knowledge",
            "high confidence 知识不能保持 freshness=stale。",
            updated_at,
            age_days,
            freshness,
            confidence,
            status,
            source_type,
        )
    if not high_change or age_days is None:
        return None
    if freshness == "current" and age_days > CURRENT_MAX_AGE_DAYS and status == "approved":
        return _finding(
            relative_path,
            "blocking",
            "expired_current_high_change",
            "高变化 approved 知识超过 current 时限，应降为 check-before-implementation 或更新来源。",
            updated_at,
            age_days,
            freshness,
            confidence,
            status,
            source_type,
        )
    if freshness == "current" and age_days > CURRENT_MAX_AGE_DAYS and confidence == "high":
        return _finding(
            relative_path,
            "blocking",
            "expired_high_confidence_current",
            "高变化 high confidence 知识超过 current 时限，应重新核对官方来源。",
            updated_at,
            age_days,
            freshness,
            confidence,
            status,
            source_type,
        )
    if freshness == "stable" and age_days > STABLE_HIGH_CHANGE_REVIEW_DAYS:
        return _finding(
            relative_path,
            "warning",
            "high_change_stable_review_due",
            "高变化知识长期标记 stable，建议复核是否应改为 check-before-implementation。",
            updated_at,
            age_days,
            freshness,
            confidence,
            status,
            source_type,
        )
    return None


def _governance_findings(asset: KnowledgeAsset, known_paths: set[str]) -> list[FreshnessFinding]:
    metadata = asset.metadata
    updated_at = metadata.get("updated_at", "")
    freshness = metadata.get("freshness", "unknown")
    confidence = metadata.get("confidence", "unknown")
    status = metadata.get("status", "unknown")
    source_type = metadata.get("source_type", "unknown")
    findings: list[FreshnessFinding] = []

    if _list_value(metadata.get("contradicted_by", "")):
        if status == "approved":
            findings.append(
                _finding(
                    asset.path,
                    "blocking",
                    "approved_contradicted_knowledge",
                    "存在 contradicted_by 的知识不能继续保持 approved。",
                    updated_at,
                    asset.age_days,
                    freshness,
                    confidence,
                    status,
                    source_type,
                )
            )
        if confidence == "high":
            findings.append(
                _finding(
                    asset.path,
                    "blocking",
                    "high_confidence_contradicted_knowledge",
                    "存在 contradicted_by 的知识不能继续保持 high confidence。",
                    updated_at,
                    asset.age_days,
                    freshness,
                    confidence,
                    status,
                    source_type,
                )
            )

    if _list_value(metadata.get("superseded_by", "")):
        if status == "approved":
            findings.append(
                _finding(
                    asset.path,
                    "blocking",
                    "approved_superseded_knowledge",
                    "已被 superseded_by 替代的知识不能继续保持 approved。",
                    updated_at,
                    asset.age_days,
                    freshness,
                    confidence,
                    status,
                    source_type,
                )
            )
        if freshness in {"current", "stable"} and confidence == "high":
            findings.append(
                _finding(
                    asset.path,
                    "blocking",
                    "current_high_confidence_superseded_knowledge",
                    "已被替代的高可信知识不能继续标记为 current/stable。",
                    updated_at,
                    asset.age_days,
                    freshness,
                    confidence,
                    status,
                    source_type,
                )
            )

    for field in ("supersedes", "superseded_by", "contradicted_by"):
        for reference in _list_value(metadata.get(field, "")):
            if _is_external_reference(reference) or reference in known_paths:
                continue
            severity = "blocking" if status == "approved" else "warning"
            findings.append(
                _finding(
                    asset.path,
                    severity,
                    f"unresolved_{field}_reference",
                    f"{field} 指向的本地知识资产不存在：{reference}",
                    updated_at,
                    asset.age_days,
                    freshness,
                    confidence,
                    status,
                    source_type,
                )
            )
    return findings


def _refresh_candidate_for_asset(asset: KnowledgeAsset) -> RefreshCandidate | None:
    if not asset.high_change:
        return None

    metadata = asset.metadata
    freshness = metadata.get("freshness", "unknown")
    confidence = metadata.get("confidence", "unknown")
    status = metadata.get("status", "unknown")
    source = _refresh_source(metadata)
    if not source:
        return None

    if freshness == "check-before-implementation":
        priority = "high" if status == "approved" or confidence == "high" else "normal"
        return _refresh_candidate(asset, "check_before_implementation", priority, source)
    if freshness == "current" and asset.age_days is not None and asset.age_days > CURRENT_REFRESH_DAYS:
        priority = "high" if status == "approved" or confidence == "high" else "normal"
        return _refresh_candidate(asset, "current_high_change_review_due", priority, source)
    if _list_value(metadata.get("superseded_by", "")) or _list_value(metadata.get("contradicted_by", "")):
        return _refresh_candidate(asset, "governance_relation_requires_review", "high", source)
    return None


def _is_knowledge_asset(path: Path, root: Path, metadata: dict[str, str]) -> bool:
    relative_path = path.relative_to(root).as_posix()
    if relative_path.startswith(("cards/", "wiki/")):
        return True
    return metadata.get("schema_version") in {"ai-local-kb-card-v1", "llm-wiki-page-v1"}


def _is_high_change(relative_path: str, metadata: dict[str, str], body: str) -> bool:
    tags = " ".join(_parse_tags(metadata.get("tags", "")))
    fields = " ".join(
        [
            relative_path,
            metadata.get("title", ""),
            metadata.get("source_type", ""),
            metadata.get("source_url", ""),
            metadata.get("source", ""),
            tags,
            body[:1000],
        ]
    ).lower()
    return any(term in fields for term in HIGH_CHANGE_TERMS)


def _refresh_source(metadata: dict[str, str]) -> str:
    for key in ("source_url", "source", "provenance"):
        value = metadata.get(key, "")
        references = _list_value(value)
        if references:
            return references[0]
        if value and not value.startswith("["):
            return value
    return ""


def _refresh_candidate(
    asset: KnowledgeAsset,
    reason: str,
    priority: str,
    source: str,
) -> RefreshCandidate:
    metadata = asset.metadata
    return RefreshCandidate(
        path=asset.path,
        reason=reason,
        priority=priority,
        updated_at=metadata.get("updated_at", ""),
        age_days=asset.age_days,
        source=source,
        freshness=metadata.get("freshness", "unknown"),
        confidence=metadata.get("confidence", "unknown"),
        status=metadata.get("status", "unknown"),
    )


def _is_external_reference(reference: str) -> bool:
    parsed = urlparse(reference)
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


def _list_value(raw_value: str) -> list[str]:
    return _parse_tags(raw_value)


def _age_days(updated_at: str, today: date) -> int | None:
    if not updated_at:
        return None
    try:
        updated_date = date.fromisoformat(updated_at[:10])
    except ValueError:
        return None
    return (today - updated_date).days


def _parse_today(raw_now: str | None) -> date:
    if not raw_now:
        return datetime.now().astimezone().date()
    return datetime.fromisoformat(raw_now).date() if "T" in raw_now else date.fromisoformat(raw_now)


def _finding(
    path: str,
    severity: str,
    code: str,
    message: str,
    updated_at: str,
    age_days: int | None,
    freshness: str,
    confidence: str,
    status: str,
    source_type: str,
) -> FreshnessFinding:
    return FreshnessFinding(
        path=path,
        severity=severity,
        code=code,
        message=message,
        updated_at=updated_at,
        age_days=age_days,
        freshness=freshness,
        confidence=confidence,
        status=status,
        source_type=source_type,
    )


def _finding_payload(finding: FreshnessFinding) -> dict[str, Any]:
    return {
        "path": finding.path,
        "severity": finding.severity,
        "code": finding.code,
        "message": finding.message,
        "updated_at": finding.updated_at,
        "age_days": finding.age_days,
        "freshness": finding.freshness,
        "confidence": finding.confidence,
        "status": finding.status,
        "source_type": finding.source_type,
    }


def _refresh_candidate_payload(candidate: RefreshCandidate) -> dict[str, Any]:
    return {
        "path": candidate.path,
        "reason": candidate.reason,
        "priority": candidate.priority,
        "updated_at": candidate.updated_at,
        "age_days": candidate.age_days,
        "source": candidate.source,
        "freshness": candidate.freshness,
        "confidence": candidate.confidence,
        "status": candidate.status,
    }
