"""当前文件作用：写入每日维护运行记录到知识库 ops/runs。"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def write_run_record(knowledge_root: Path | str, *, date: str, payload: dict[str, Any]) -> Path:
    """写入每日运维运行记录。

    :param knowledge_root: 知识库根目录。
    :param date: 运行日期，格式 YYYY-MM-DD。
    :param payload: 维护脚本或 CLI 汇总出的结构化结果。
    :return: 写入的 JSON 路径。
    """

    root = Path(knowledge_root).resolve()
    record_dir = root / "ops" / "runs"
    record_dir.mkdir(parents=True, exist_ok=True)
    record_path = (record_dir / f"{date}.json").resolve()
    if root not in record_path.parents:
        raise ValueError("run record path escaped knowledge_root")

    record = {
        "date": date,
        "recorded_at": payload.get(
            "recorded_at",
            datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        ),
        "status": payload.get("status", "unknown"),
        "topic": payload.get("topic", ""),
        "topics": payload.get("topics", []),
        "topic_runs": payload.get("topic_runs", []),
        "steps": payload.get("steps", []),
        "paths": payload.get("paths", {}),
        "failed_sources": payload.get("failed_sources", []),
        "index": payload.get("index", {}),
        "cards": payload.get("cards", {}),
        "freshness_audit": payload.get("freshness_audit", {}),
        "eval": payload.get("eval", {}),
        "control_char": payload.get("control_char", {}),
        "started_at": payload.get("started_at", ""),
        "finished_at": payload.get("finished_at", ""),
    }
    if "email" in payload:
        record["email"] = payload.get("email", {})
    record_path.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return record_path


def load_payload(payload_path: Path | str) -> dict[str, Any]:
    """读取维护运行 payload JSON。

    :param payload_path: payload JSON 路径。
    :return: 字典 payload。
    """

    payload = json.loads(Path(payload_path).read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("run record payload must be a JSON object")
    return payload
