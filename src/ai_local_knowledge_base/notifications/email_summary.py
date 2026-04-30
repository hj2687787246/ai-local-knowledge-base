"""当前文件作用：生成和发送每日 sources JSON 的邮件摘要。"""

from __future__ import annotations

import json
import os
import smtplib
from email.message import EmailMessage
from pathlib import Path
from typing import Any

from ai_local_knowledge_base.collectors.daily import SourceItem, daily_final_score, load_source_items
from ai_local_knowledge_base.config import NotificationConfig


def send_daily_email_summary(
    sources_path: Path | str,
    settings: NotificationConfig,
    *,
    dry_run: bool | None = None,
    preview_path: Path | str | None = None,
) -> dict[str, object]:
    """发送或预览每日邮件摘要。

    :param sources_path: 日报 sources JSON。
    :param settings: 通知配置；SMTP 密码只通过其中的环境变量名读取。
    :param dry_run: 覆盖配置中的 dry-run 开关。
    :param preview_path: dry-run 预览邮件输出路径。
    :return: 结构化执行结果。
    """

    effective_dry_run = settings.dry_run if dry_run is None else dry_run
    payload = _load_sources_payload(sources_path)
    topic = str(payload.get("topic", "AI-KB"))
    date = str(payload.get("date", ""))
    items = load_source_items(sources_path)
    failed_sources = list(payload.get("failed_sources", []))
    subject = f"[AI-KB] {topic} 技术日报 {date}".strip()
    body = build_daily_email_body(topic=topic, date=date, items=items, failed_sources=failed_sources)

    if effective_dry_run:
        preview = Path(preview_path) if preview_path else Path(sources_path).with_suffix(".email-preview.txt")
        preview.parent.mkdir(parents=True, exist_ok=True)
        preview.write_text(_render_preview(subject, settings, body), encoding="utf-8")
        return {
            "status": "dry_run",
            "dry_run": True,
            "sent": False,
            "subject": subject,
            "preview_path": str(preview),
            "recipient_count": len(settings.email_to),
        }

    if not settings.email_enabled:
        return {"status": "disabled", "dry_run": False, "sent": False, "subject": subject}

    password = os.environ.get(settings.smtp_password_env)
    if not password:
        return {
            "status": "blocked",
            "dry_run": False,
            "sent": False,
            "subject": subject,
            "error": f"Missing SMTP password env: {settings.smtp_password_env}",
        }

    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = settings.email_from
    message["To"] = ", ".join(settings.email_to)
    message.set_content(body)

    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=20) as smtp:
        if settings.use_tls:
            smtp.starttls()
        if settings.smtp_username:
            smtp.login(settings.smtp_username, password)
        smtp.send_message(message)

    return {
        "status": "sent",
        "dry_run": False,
        "sent": True,
        "subject": subject,
        "recipient_count": len(settings.email_to),
    }


def build_daily_email_body(
    *,
    topic: str,
    date: str,
    items: list[SourceItem],
    failed_sources: list[object],
) -> str:
    """构造日报邮件正文。

    :param topic: 主题。
    :param date: 日期。
    :param items: 来源条目。
    :param failed_sources: 采集失败来源。
    :return: 纯文本邮件正文。
    """

    ranked = sorted(items, key=lambda item: (-daily_final_score(item), item.title.lower()))
    top_items = ranked[:5]
    lines = [
        f"{topic} 技术日报 {date}",
        "",
        "1. 今日结论",
    ]
    if top_items:
        for item in top_items:
            lines.append(f"- {item.title}：{item.summary_zh or '暂无摘要'} 来源：{item.url}")
    else:
        lines.append("- 今日没有可用来源。")

    lines.extend(
        [
            "",
            "2. 技术点",
            *_topic_lines(top_items),
            "",
            "3. 创新点",
            *_innovation_lines(top_items),
            "",
            "4. 可借鉴实现",
            *_implementation_lines(top_items),
            "",
            "5. 风险和不成熟点",
            *_risk_lines(top_items),
            "",
            "6. 建议沉淀为知识卡片",
            *_card_candidate_lines(top_items),
            "",
            "7. 失败来源",
            *_failed_source_lines(failed_sources),
        ]
    )
    return "\n".join(lines).strip() + "\n"


def _load_sources_payload(sources_path: Path | str) -> dict[str, Any]:
    return json.loads(Path(sources_path).read_text(encoding="utf-8"))


def _render_preview(subject: str, settings: NotificationConfig, body: str) -> str:
    return "\n".join(
        [
            f"Subject: {subject}",
            f"From: {settings.email_from}",
            f"To: {', '.join(settings.email_to)}",
            "",
            body,
        ]
    )


def _topic_lines(items: list[SourceItem]) -> list[str]:
    return [f"- {item.title}：标签 {', '.join(item.tags) or '未标注'}，来源 {item.url}" for item in items] or ["- 暂无。"]


def _innovation_lines(items: list[SourceItem]) -> list[str]:
    return [f"- {item.title}：关注其实现差异、架构取舍或评估方法。" for item in items] or ["- 暂无。"]


def _implementation_lines(items: list[SourceItem]) -> list[str]:
    return [
        f"- {item.title}：可参考接口、目录结构、测试或运维做法；采用前需结合本地项目调整。"
        for item in items
    ] or ["- 暂无。"]


def _risk_lines(items: list[SourceItem]) -> list[str]:
    lines = []
    for item in items:
        low_heat = "低热度但可关注；" if item.popularity_score < 0.2 else ""
        lines.append(f"- {item.title}：{low_heat}source_type={item.source_type}，编码前核对来源和更新时间。")
    return lines or ["- 暂无。"]


def _card_candidate_lines(items: list[SourceItem]) -> list[str]:
    return [f"- {item.title}：来源 {item.url}，推荐理由：{item.summary_zh or '候选资料。'}" for item in items] or ["- 暂无。"]


def _failed_source_lines(failed_sources: list[object]) -> list[str]:
    if not failed_sources:
        return ["- 无。"]
    lines = []
    for source in failed_sources:
        if isinstance(source, dict):
            lines.append(f"- {source.get('source', 'unknown')}：{source.get('error', '')}")
        else:
            lines.append(f"- {source}")
    return lines
