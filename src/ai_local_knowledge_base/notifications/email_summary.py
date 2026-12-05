"""当前文件作用：生成和发送每日 sources JSON 的邮件摘要。"""

from __future__ import annotations

import json
import os
import smtplib
import urllib.error
import urllib.request
from email.message import EmailMessage
from pathlib import Path
from typing import Any

from ai_local_knowledge_base.collectors.daily import SourceItem, daily_final_score, load_source_items
from ai_local_knowledge_base.config import NotificationConfig
from ai_local_knowledge_base.curators.cards import candidate_card_path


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
    model_summary, summarizer_status = _build_model_summary_if_enabled(
        topic=topic,
        date=date,
        items=items,
        failed_sources=failed_sources,
        settings=settings,
    )
    body = build_daily_email_body(
        topic=topic,
        date=date,
        items=items,
        failed_sources=failed_sources,
        sources_path=Path(sources_path),
        sources_payload=payload,
        model_summary=model_summary,
        summarizer_status=summarizer_status,
    )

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
            "summarizer_status": summarizer_status,
        }

    if not settings.email_enabled:
        return {
            "status": "disabled",
            "dry_run": False,
            "sent": False,
            "subject": subject,
            "summarizer_status": summarizer_status,
        }

    password = os.environ.get(settings.smtp_password_env)
    if not password:
        return {
            "status": "blocked",
            "dry_run": False,
            "sent": False,
            "subject": subject,
            "error": f"Missing SMTP password env: {settings.smtp_password_env}",
            "summarizer_status": summarizer_status,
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
        "summarizer_status": summarizer_status,
    }


def build_daily_email_body(
    *,
    topic: str,
    date: str,
    items: list[SourceItem],
    failed_sources: list[object],
    sources_path: Path | None = None,
    sources_payload: dict[str, Any] | None = None,
    model_summary: str = "",
    summarizer_status: str = "disabled",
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
        "1. 模型中文总结",
    ]
    if model_summary.strip():
        lines.extend(
            [
                model_summary.strip(),
                "",
                "2. 今日覆盖总览",
                *_coverage_summary_lines(sources_payload, sources_path),
                "",
                "3. 各主题 Top 3",
                *_topic_top_lines(sources_payload, per_topic=3),
                "",
                "4. 来源追溯（全局 Top 5）",
                *_source_trace_lines(top_items),
                "",
                "5. 已自动沉淀为候选知识卡片",
                *_card_candidate_lines(top_items, sources_path, sources_payload),
                "",
                "6. 本地落盘位置",
                *_local_path_lines(sources_path, date),
                "",
                "7. 失败来源",
                *_failed_source_lines(failed_sources),
            ]
        )
        return "\n".join(lines).strip() + "\n"
    else:
        lines.extend([f"模型中文总结暂不可用（{summarizer_status}），以下为规则摘要。", ""])

    lines.extend(
        [
            "2. 今日结论",
        ]
    )
    if top_items:
        for item in top_items:
            lines.append(f"- {item.title}：{item.summary_zh or '暂无摘要'} 来源：{item.url}")
    else:
        lines.append("- 今日没有可用来源。")

    lines.extend(
        [
            "",
            "3. 今日覆盖总览",
            *_coverage_summary_lines(sources_payload, sources_path),
            "",
            "4. 各主题 Top 3",
            *_topic_top_lines(sources_payload, per_topic=3),
            "",
            "5. 技术点（全局 Top 5）",
            *_topic_lines(top_items),
            "",
            "6. 创新点（全局 Top 5）",
            *_innovation_lines(top_items),
            "",
            "7. 可借鉴实现（全局 Top 5）",
            *_implementation_lines(top_items),
            "",
            "8. 风险和不成熟点（全局 Top 5）",
            *_risk_lines(top_items),
            "",
            "9. 已自动沉淀为候选知识卡片",
            *_card_candidate_lines(top_items, sources_path, sources_payload),
            "",
            "10. 本地落盘位置",
            *_local_path_lines(sources_path, date),
            "",
            "11. 失败来源",
            *_failed_source_lines(failed_sources),
        ]
    )
    return "\n".join(lines).strip() + "\n"


def _build_model_summary_if_enabled(
    *,
    topic: str,
    date: str,
    items: list[SourceItem],
    failed_sources: list[object],
    settings: NotificationConfig,
) -> tuple[str, str]:
    if not settings.summarizer_enabled:
        return "", "disabled"
    if settings.summarizer_provider not in {"dashscope_chat", "xiaomi_mimo_chat"}:
        return "", f"unsupported_provider:{settings.summarizer_provider}"
    try:
        summary = _summarize_with_openai_compatible_chat(
            topic=topic,
            date=date,
            items=items,
            failed_sources=failed_sources,
            settings=settings,
        )
        return summary, settings.summarizer_provider
    except Exception as exc:
        error = str(exc).replace("\r", " ").replace("\n", " ").strip()
        detail = f":{error[:160]}" if error else ""
        return "", f"{settings.summarizer_provider}_error:{exc.__class__.__name__}{detail}"


def _build_summary_prompt(topic: str, date: str, items: list[SourceItem], failed_sources: list[object]) -> str:
    source_payload = [
        {
            "index": index,
            "title": item.title,
            "url": item.url,
            "source_type": item.source_type,
            "summary": item.summary_zh,
            "tags": list(item.tags),
            "popularity_score": item.popularity_score,
            "popularity_signals": item.popularity_signals,
            "final_score": daily_final_score(item),
        }
        for index, item in enumerate(items, start=1)
    ]
    return (
        "你是 AI 应用开发方向的每日技术情报编辑。请只根据下面 JSON 来源生成中文邮件摘要。\n"
        "要求：\n"
        "1. 用中文解释英文标题和英文摘要，让初学 AI 应用开发的人能看懂。\n"
        "2. 不要编造来源中没有的信息；不确定就写“需要进一步查看原文”。\n"
        "3. 保留来源编号，便于回到邮件里的 URL 追溯。\n"
        "4. 输出固定栏目：今日重点、技术点、创新点、可借鉴实现、风险/不成熟点、已自动沉淀的候选知识卡片。\n"
        "5. 每个栏目 2-5 条，语言简洁，避免英文堆砌。\n\n"
        f"主题：{topic}\n"
        f"日期：{date}\n"
        f"失败来源：{json.dumps(failed_sources, ensure_ascii=False)}\n"
        f"来源 JSON：\n{json.dumps(source_payload, ensure_ascii=False, indent=2)}\n"
    )


def _summarize_with_openai_compatible_chat(
    *,
    topic: str,
    date: str,
    items: list[SourceItem],
    failed_sources: list[object],
    settings: NotificationConfig,
) -> str:
    api_key = os.environ.get(settings.summarizer_api_key_env, "").strip()
    if not api_key:
        raise RuntimeError(f"missing_{settings.summarizer_api_key_env}")
    ranked = sorted(items, key=lambda item: (-daily_final_score(item), item.title.lower()))
    prompt = _build_summary_prompt(topic, date, ranked[: max(settings.summarizer_top_k, 1)], failed_sources)
    payload: dict[str, object] = {
        "model": settings.summarizer_model,
        "messages": [
            {"role": "system", "content": "你是中文技术情报编辑，只输出中文邮件摘要。"},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.2,
    }
    response = _post_openai_compatible_chat_json(
        f"{settings.summarizer_api_base.rstrip('/')}/chat/completions",
        {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        payload,
        max(settings.summarizer_timeout_seconds, 1),
    )
    choices = response.get("choices")
    if not isinstance(choices, list) or not choices:
        raise RuntimeError("chat_missing_choices")
    first = choices[0]
    if not isinstance(first, dict):
        raise RuntimeError("chat_invalid_choice")
    message = first.get("message")
    if not isinstance(message, dict):
        raise RuntimeError("chat_missing_message")
    content = str(message.get("content", "")).strip()
    if not content:
        raise RuntimeError("chat_empty_summary")
    return content


def _post_openai_compatible_chat_json(
    url: str,
    headers: dict[str, str],
    payload: dict[str, object],
    timeout: int,
) -> dict[str, object]:
    request = urllib.request.Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"chat_http_{exc.code}:{detail[:200]}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"chat_url_error:{exc.reason}") from exc
    decoded = json.loads(raw)
    if not isinstance(decoded, dict):
        raise RuntimeError("chat_invalid_json")
    return decoded


def _coverage_summary_lines(sources_payload: dict[str, Any] | None, sources_path: Path | None) -> list[str]:
    """生成邮件覆盖范围摘要，说明 Top 5 只是正文展开范围。"""
    payload = sources_payload or {}
    items = [item for item in list(payload.get("items", [])) if isinstance(item, dict)]
    topic_runs = [run for run in list(payload.get("topic_runs", [])) if isinstance(run, dict)]
    card_paths = list(payload.get("card_paths", []))
    topics = {str(item.get("topic") or payload.get("topic") or "未标注") for item in items}
    topic_count = len(topic_runs) or len(topics)
    lines = [f"- 本次总览覆盖 {topic_count} 个主题、{len(items)} 条来源。"]
    if card_paths:
        lines.append(f"- 已自动沉淀 {len(card_paths)} 张候选知识卡片，状态为 candidate。")
    lines.append("- 邮件正文只展开每个主题 Top 3 和全局 Top 5，完整清单以 sources JSON 为准。")
    if sources_path is not None:
        lines.append(f"- 完整 sources JSON：{sources_path}")
    return lines


def _topic_top_lines(sources_payload: dict[str, Any] | None, *, per_topic: int = 3) -> list[str]:
    """按主题展示高分来源，避免多主题日报只看见全局 Top 5。"""
    payload = sources_payload or {}
    raw_items = [item for item in list(payload.get("items", [])) if isinstance(item, dict)]
    if not raw_items:
        return ["- 暂无。"]

    grouped: dict[str, list[dict[str, Any]]] = {}
    for item in raw_items:
        topic = str(item.get("topic") or payload.get("topic") or "未标注")
        grouped.setdefault(topic, []).append(item)

    lines: list[str] = []
    limit = max(per_topic, 1)
    for topic in sorted(grouped):
        items = sorted(grouped[topic], key=lambda item: (-_source_item_score(item), str(item.get("title", "")).lower()))
        lines.append(f"- {topic}（{len(items)} 条）：")
        for item in items[:limit]:
            title = str(item.get("title") or "未命名来源")
            source_type = str(item.get("source_type") or "unknown")
            url = str(item.get("url") or "")
            lines.append(f"  - {title} | {source_type} | {url}")
    return lines


def _source_item_score(item: dict[str, Any]) -> float:
    """读取来源评分，兼容 daily sources 中的 final_score 和 score。"""
    raw_score = item.get("final_score", item.get("score", 0.0))
    try:
        return float(raw_score)
    except (TypeError, ValueError):
        return 0.0


def _local_path_lines(sources_path: Path | None, date: str) -> list[str]:
    if sources_path is None:
        return ["- 未提供 sources JSON 路径。"]
    daily_path = sources_path.with_name(f"{date}.md") if date else sources_path.parent
    knowledge_root = _infer_knowledge_root_from_sources_path(sources_path)
    topic_slug = sources_path.parent.name
    lines = [
        f"- 日报 Markdown：{daily_path}",
        f"- 来源 JSON：{sources_path}",
    ]
    if knowledge_root is not None:
        lines.append(f"- 候选知识卡片目录：{knowledge_root / 'cards' / topic_slug}")
        lines.append("- 当前采集器主要保存来源元数据、评分和链接；完整网页正文未作为 raw snapshot 落盘。")
    return lines


def _infer_knowledge_root_from_sources_path(sources_path: Path) -> Path | None:
    if sources_path.parent.parent.name == "daily":
        return sources_path.parent.parent.parent
    return None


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


def _source_trace_lines(items: list[SourceItem]) -> list[str]:
    return [f"- 来源{index}：{item.title} | {item.source_type} | {item.url}" for index, item in enumerate(items, start=1)] or ["- 暂无。"]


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


def _card_candidate_lines(
    items: list[SourceItem],
    sources_path: Path | None,
    sources_payload: dict[str, Any] | None = None,
) -> list[str]:
    if not items:
        return ["- 暂无。"]
    explicit_card_paths = list((sources_payload or {}).get("card_paths", []))
    if explicit_card_paths:
        return [f"- 已写入 {path}，状态 candidate。" for path in explicit_card_paths]
    knowledge_root = _infer_knowledge_root_from_sources_path(sources_path) if sources_path else None
    topic = sources_path.parent.name.replace("-", " ") if sources_path else "unknown"
    lines = []
    for item in items:
        if knowledge_root is not None:
            path = candidate_card_path(knowledge_root, topic=topic, title=item.title)
            lines.append(f"- {item.title}：已写入 {path}，状态 candidate，来源 {item.url}")
        else:
            lines.append(f"- {item.title}：已按 candidate 卡片规则沉淀，文件名 candidate-{_email_slugify(item.title)}.md，来源 {item.url}")
    return lines


def _email_slugify(text: str) -> str:
    return "".join(char.lower() if char.isalnum() or "\u4e00" <= char <= "\u9fff" else "-" for char in text).strip("-")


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
