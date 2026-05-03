"""当前文件作用：汇总本地知识库运行态健康检查。"""

from __future__ import annotations

import csv
import json
import platform
import subprocess
from datetime import date, datetime, time
from pathlib import Path
from typing import Any

from ai_local_knowledge_base.storage.card_schema import validate_card_file
from ai_local_knowledge_base.storage.freshness_audit import build_freshness_audit
from ai_local_knowledge_base.storage.manifest import detect_stale_records, load_manifest_records, scan_markdown_files
from ai_local_knowledge_base.storage.sqlite_index import sqlite_index_schema_status
from ai_local_knowledge_base.storage.vector_index import VECTOR_SCHEMA_VERSION
from ai_local_knowledge_base.storage.wiki_schema import is_wiki_page, lint_wiki_file, validate_wiki_file


DEFAULT_SCHEDULED_TASK_NAME = "AI-KB-Daily-Maintenance"
DEFAULT_EVAL_THRESHOLDS = {
    "question_count": 20,
    "top_k_hit_rate": 0.90,
    "mrr": 0.80,
    "source_completeness": 1.0,
    "answer_point_coverage": 0.90,
}
ZERO_VIOLATION_METRICS = (
    "sensitive_leakage_count",
    "stale_knowledge_hit_count",
    "must_not_include_violation_count",
)


def build_health_report(
    config: Any,
    *,
    now: str | None = None,
    max_run_age_hours: int = 26,
    scheduled_task_name: str = DEFAULT_SCHEDULED_TASK_NAME,
    skip_scheduled_task: bool = False,
    eval_thresholds: dict[str, float] | None = None,
    allow_email_dry_run: bool = False,
) -> dict[str, Any]:
    """构造运行态健康报告，失败项用于机器门禁。"""

    current_time = _parse_now(now)
    thresholds = eval_thresholds or DEFAULT_EVAL_THRESHOLDS
    checks = {
        "knowledge_root": _check_knowledge_root(config.knowledge_root),
        "scheduled_task": _check_scheduled_task(scheduled_task_name, skip=skip_scheduled_task),
        "latest_run": _check_latest_run(config.knowledge_root, current_time=current_time, max_age_hours=max_run_age_hours),
        "collection_output": _check_collection_output(config.knowledge_root),
        "email_delivery": _check_email_delivery(
            config.knowledge_root,
            email_enabled=config.notifications.email_enabled,
            allow_dry_run=allow_email_dry_run,
        ),
        "model_summary": _check_model_summary(
            config.knowledge_root,
            summarizer_enabled=config.notifications.summarizer_enabled,
        ),
        "eval_quality": _check_eval_quality(config.knowledge_root, thresholds=thresholds),
        "freshness_audit": _check_freshness_audit(config.knowledge_root, now=now),
        "sqlite_schema": _check_sqlite_schema(config.index.sqlite_dir / "kb.sqlite3"),
        "manifest": _check_manifest(config.knowledge_root, config.index.manifest_dir / "manifest.json"),
        "vector_index": _check_vector_index(config.index.vector_dir / "vectors.json"),
        "cards": _check_cards(config.knowledge_root),
        "wiki": _check_wiki(config.knowledge_root),
    }
    return {
        "status": "healthy" if _all_required_checks_ok(checks) else "unhealthy",
        "generated_at": current_time.isoformat(timespec="seconds"),
        "knowledge_root": str(config.knowledge_root),
        "checks": checks,
    }


def build_status_report(
    config: Any,
    *,
    now: str | None = None,
    max_run_age_hours: int = 26,
    scheduled_task_name: str = DEFAULT_SCHEDULED_TASK_NAME,
    skip_scheduled_task: bool = False,
    eval_thresholds: dict[str, float] | None = None,
    allow_email_dry_run: bool = False,
) -> dict[str, Any]:
    """构造给人看的运行摘要；不作为失败门禁。"""

    health = build_health_report(
        config,
        now=now,
        max_run_age_hours=max_run_age_hours,
        scheduled_task_name=scheduled_task_name,
        skip_scheduled_task=skip_scheduled_task,
        eval_thresholds=eval_thresholds,
        allow_email_dry_run=allow_email_dry_run,
    )
    latest = _latest_run_record(config.knowledge_root)
    return {
        "status": health["status"],
        "knowledge_root": str(config.knowledge_root),
        "latest_run": _latest_run_summary(latest),
        "health": {
            name: {"status": check["status"], "summary": check.get("summary", "")}
            for name, check in health["checks"].items()
        },
    }


def _check_knowledge_root(knowledge_root: Path) -> dict[str, Any]:
    if knowledge_root.is_dir():
        return {"status": "ok", "summary": "knowledge root exists", "path": str(knowledge_root)}
    return {"status": "fail", "summary": "knowledge root missing", "path": str(knowledge_root)}


def _check_scheduled_task(task_name: str, *, skip: bool) -> dict[str, Any]:
    if skip:
        return {"status": "skipped", "summary": "scheduled task check skipped"}
    if platform.system().lower() != "windows":
        return {"status": "skipped", "summary": "scheduled task check only runs on Windows"}
    result = subprocess.run(
        ["schtasks", "/Query", "/TN", task_name, "/FO", "CSV", "/V"],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode == 0:
        task_status = _parse_scheduled_task_status(result.stdout)
        last_result = task_status.get("last_result")
        if isinstance(last_result, int) and last_result != 0:
            return {
                "status": "fail",
                "summary": "scheduled task last run failed",
                "task_name": task_name,
                **task_status,
            }
        return {"status": "ok", "summary": "scheduled task registered", "task_name": task_name, **task_status}
    return {
        "status": "fail",
        "summary": "scheduled task not registered",
        "task_name": task_name,
        "stderr": result.stderr.strip(),
    }


def _parse_scheduled_task_status(raw_csv: str) -> dict[str, Any]:
    try:
        rows = list(csv.DictReader(raw_csv.splitlines()))
    except csv.Error:
        return {}
    if not rows:
        return {}

    row = rows[0]
    status: dict[str, Any] = {}
    for source_key, target_key in (
        ("Last Run Time", "last_run_time"),
        ("Next Run Time", "next_run_time"),
        ("Status", "task_status"),
    ):
        value = str(row.get(source_key, "") or "").strip()
        if value:
            status[target_key] = value

    raw_last_result = str(row.get("Last Result", "") or "").strip()
    parsed_last_result = _parse_task_last_result(raw_last_result)
    if parsed_last_result is not None:
        status["last_result"] = parsed_last_result
    elif raw_last_result:
        status["last_result_raw"] = raw_last_result
    return status


def _parse_task_last_result(raw_value: str) -> int | None:
    if not raw_value:
        return None
    try:
        if raw_value.lower().startswith("0x"):
            return int(raw_value, 16)
        return int(raw_value)
    except ValueError:
        return None


def _check_latest_run(knowledge_root: Path, *, current_time: datetime, max_age_hours: int) -> dict[str, Any]:
    latest = _latest_run_record(knowledge_root)
    if latest is None:
        return {"status": "fail", "summary": "no run record found"}

    record_time = _run_record_time(latest)
    age_hours = (current_time - record_time).total_seconds() / 3600
    failed_steps = [
        step
        for step in latest.get("steps", [])
        if isinstance(step, dict) and step.get("status") not in {"completed", "skipped"}
    ]
    if latest.get("status") != "completed":
        return {
            "status": "fail",
            "summary": "latest run is not completed",
            "date": latest.get("date", ""),
            "run_status": latest.get("status", "unknown"),
        }
    if age_hours > max_age_hours:
        return {
            "status": "fail",
            "summary": "latest run is stale",
            "date": latest.get("date", ""),
            "age_hours": round(age_hours, 2),
            "max_age_hours": max_age_hours,
        }
    if failed_steps:
        return {
            "status": "fail",
            "summary": "latest run has failed steps",
            "date": latest.get("date", ""),
            "failed_steps": failed_steps,
        }
    return {
        "status": "ok",
        "summary": "latest run completed recently",
        "date": latest.get("date", ""),
        "age_hours": round(age_hours, 2),
    }


def _check_collection_output(knowledge_root: Path) -> dict[str, Any]:
    latest = _latest_run_record(knowledge_root)
    if latest is None:
        return {"status": "fail", "summary": "no run record found"}

    item_count = 0
    daily_step_count = 0
    for step in latest.get("steps", []):
        if not isinstance(step, dict) or not str(step.get("name", "")).startswith("daily build"):
            continue
        daily_step_count += 1
        payload = step.get("payload")
        if isinstance(payload, dict):
            item_count += int(payload.get("item_count") or 0)

    if daily_step_count == 0:
        return {"status": "fail", "summary": "latest run has no daily build step", "date": latest.get("date", "")}
    if item_count <= 0:
        return {
            "status": "fail",
            "summary": "latest run collected no source items",
            "date": latest.get("date", ""),
            "daily_step_count": daily_step_count,
            "failed_sources": latest.get("failed_sources", [])[:10],
        }
    return {
        "status": "ok",
        "summary": "latest run collected source items",
        "date": latest.get("date", ""),
        "daily_step_count": daily_step_count,
        "item_count": item_count,
    }


def _check_email_delivery(knowledge_root: Path, *, email_enabled: bool, allow_dry_run: bool) -> dict[str, Any]:
    latest = _latest_run_record(knowledge_root)
    if latest is None:
        return {"status": "fail", "summary": "no run record found"}
    if not email_enabled:
        return {"status": "ok", "summary": "email notification disabled by config"}

    email = latest.get("email")
    if not isinstance(email, dict) or not email:
        return {"status": "fail", "summary": "latest run has no email result", "date": latest.get("date", "")}

    status = str(email.get("status", ""))
    if status == "sent":
        return {
            "status": "ok",
            "summary": "latest run sent email",
            "date": latest.get("date", ""),
            "recipient_count": email.get("recipient_count", 0),
        }
    if allow_dry_run and status == "dry_run":
        return {
            "status": "ok",
            "summary": "latest run email dry-run accepted",
            "date": latest.get("date", ""),
            "recipient_count": email.get("recipient_count", 0),
        }
    return {
        "status": "fail",
        "summary": "latest run did not send email",
        "date": latest.get("date", ""),
        "email_status": status or "missing",
    }


def _check_model_summary(knowledge_root: Path, *, summarizer_enabled: bool) -> dict[str, Any]:
    latest = _latest_run_record(knowledge_root)
    if latest is None:
        return {"status": "fail", "summary": "no run record found"}
    if not summarizer_enabled:
        return {"status": "ok", "summary": "model summarizer disabled by config"}

    email = latest.get("email")
    if not isinstance(email, dict) or not email:
        return {"status": "fail", "summary": "latest run has no email result", "date": latest.get("date", "")}

    status = str(email.get("summarizer_status", ""))
    if status == "dashscope_chat":
        return {"status": "ok", "summary": "Qwen summary generated", "date": latest.get("date", "")}
    return {
        "status": "fail",
        "summary": "Qwen summary did not complete",
        "date": latest.get("date", ""),
        "summarizer_status": status or "missing",
    }


def _check_eval_quality(knowledge_root: Path, *, thresholds: dict[str, float]) -> dict[str, Any]:
    latest = _latest_run_record(knowledge_root)
    if latest is None:
        return {"status": "fail", "summary": "no run record found"}

    eval_report = latest.get("eval")
    if not isinstance(eval_report, dict) or not eval_report:
        return {"status": "fail", "summary": "latest run has no evaluation report"}

    failures: list[dict[str, Any]] = []
    metrics: dict[str, float] = {}
    for metric, minimum in thresholds.items():
        value = _number_metric(eval_report.get(metric))
        if value is None:
            failures.append({"metric": metric, "reason": "missing", "minimum": minimum})
            continue
        metrics[metric] = value
        if value < minimum:
            failures.append({"metric": metric, "value": value, "minimum": minimum})

    for metric in ZERO_VIOLATION_METRICS:
        value = _number_metric(eval_report.get(metric))
        if value is None:
            failures.append({"metric": metric, "reason": "missing", "required": 0})
            continue
        metrics[metric] = value
        if value != 0:
            failures.append({"metric": metric, "value": value, "required": 0})

    if failures:
        return {
            "status": "fail",
            "summary": "eval quality below gate",
            "date": latest.get("date", ""),
            "metrics": metrics,
            "failures": failures,
        }
    return {
        "status": "ok",
        "summary": "eval quality meets gate",
        "date": latest.get("date", ""),
        "metrics": metrics,
    }


def _check_freshness_audit(knowledge_root: Path, *, now: str | None) -> dict[str, Any]:
    report = build_freshness_audit(knowledge_root, now=now)
    if report["status"] == "ok":
        return {
            "status": "ok",
            "summary": "freshness audit has no blocking findings",
            "checked_count": report["checked_count"],
            "high_change_count": report["high_change_count"],
            "warning_count": report["warning_count"],
            "refresh_candidate_count": report.get("refresh_candidate_count", 0),
            "refresh_candidates": report.get("refresh_candidates", [])[:10],
        }
    return {
        "status": "fail",
        "summary": "freshness audit has blocking findings",
        "checked_count": report["checked_count"],
        "high_change_count": report["high_change_count"],
        "blocking_count": report["blocking_count"],
        "warning_count": report["warning_count"],
        "refresh_candidate_count": report.get("refresh_candidate_count", 0),
        "refresh_candidates": report.get("refresh_candidates", [])[:10],
        "findings": report["findings"][:10],
    }


def _check_sqlite_schema(sqlite_path: Path) -> dict[str, Any]:
    status = sqlite_index_schema_status(sqlite_path)
    if status == "current":
        return {"status": "ok", "summary": "sqlite schema is current", "path": str(sqlite_path)}
    return {"status": "fail", "summary": status, "path": str(sqlite_path)}


def _check_manifest(knowledge_root: Path, manifest_path: Path) -> dict[str, Any]:
    if not manifest_path.is_file():
        return {"status": "fail", "summary": "manifest missing", "path": str(manifest_path)}
    try:
        records = load_manifest_records(manifest_path)
        checked = detect_stale_records(records, knowledge_root)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        return {"status": "fail", "summary": "manifest unreadable", "error": str(exc)}
    stale = [record.relative_path for record in checked if record.index_status != "fresh"]
    if stale:
        return {"status": "fail", "summary": "manifest has non-fresh records", "count": len(stale), "examples": stale[:5]}
    return {"status": "ok", "summary": "manifest is fresh", "record_count": len(checked)}


def _check_vector_index(vector_path: Path) -> dict[str, Any]:
    if not vector_path.is_file():
        return {"status": "fail", "summary": "vector index missing", "path": str(vector_path)}
    try:
        payload = json.loads(vector_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return {"status": "fail", "summary": "vector index unreadable", "error": str(exc)}
    if payload.get("schema_version") != VECTOR_SCHEMA_VERSION:
        return {
            "status": "fail",
            "summary": "vector schema is not current",
            "schema_version": payload.get("schema_version", ""),
        }
    return {
        "status": "ok",
        "summary": "vector index is readable",
        "schema_version": payload.get("schema_version", ""),
        "document_count": payload.get("document_count", 0),
    }


def _check_cards(knowledge_root: Path) -> dict[str, Any]:
    invalid: list[dict[str, Any]] = []
    card_count = 0
    for path in scan_markdown_files(knowledge_root):
        if "/cards/" not in f"/{path.relative_to(knowledge_root).as_posix()}":
            continue
        card_count += 1
        result = validate_card_file(path)
        if not result.valid:
            invalid.append({"path": result.path, "errors": result.errors})
    if invalid:
        return {"status": "fail", "summary": "card schema errors", "card_count": card_count, "invalid": invalid[:10]}
    return {"status": "ok", "summary": "cards validate", "card_count": card_count}


def _check_wiki(knowledge_root: Path) -> dict[str, Any]:
    invalid: list[dict[str, Any]] = []
    findings: list[dict[str, str]] = []
    page_count = 0
    for path in scan_markdown_files(knowledge_root):
        if not is_wiki_page(path):
            continue
        page_count += 1
        result = validate_wiki_file(path)
        if not result.valid:
            invalid.append({"path": result.path, "errors": result.errors})
        for finding in lint_wiki_file(path):
            findings.append({"path": str(path), "finding": finding})
    if invalid or findings:
        return {
            "status": "fail",
            "summary": "wiki governance errors",
            "wiki_page_count": page_count,
            "invalid": invalid[:10],
            "findings": findings[:10],
        }
    return {"status": "ok", "summary": "wiki validate and lint", "wiki_page_count": page_count}


def _latest_run_record(knowledge_root: Path) -> dict[str, Any] | None:
    record_dir = knowledge_root / "ops" / "runs"
    if not record_dir.is_dir():
        return None
    paths = sorted(record_dir.glob("*.json"), key=lambda path: path.stem)
    if not paths:
        return None
    payload = json.loads(paths[-1].read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        return None
    return payload


def _latest_run_summary(record: dict[str, Any] | None) -> dict[str, Any]:
    if record is None:
        return {"status": "missing"}
    return {
        "date": record.get("date", ""),
        "status": record.get("status", "unknown"),
        "recorded_at": record.get("recorded_at", ""),
        "finished_at": record.get("finished_at", ""),
        "email": record.get("email", {}),
        "eval": record.get("eval", {}),
    }


def _run_record_time(record: dict[str, Any]) -> datetime:
    raw_time = str(record.get("finished_at") or record.get("recorded_at") or "")
    if raw_time:
        try:
            return datetime.fromisoformat(raw_time)
        except ValueError:
            pass
    raw_date = str(record.get("date") or date.today().isoformat())
    return datetime.combine(date.fromisoformat(raw_date), time(hour=10)).astimezone()


def _parse_now(raw_now: str | None) -> datetime:
    if raw_now:
        return datetime.fromisoformat(raw_now)
    return datetime.now().astimezone()


def _number_metric(value: object) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int | float):
        return float(value)
    return None


def _all_required_checks_ok(checks: dict[str, dict[str, Any]]) -> bool:
    return all(check["status"] in {"ok", "skipped"} for check in checks.values())
