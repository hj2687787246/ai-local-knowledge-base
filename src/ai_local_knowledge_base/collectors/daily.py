"""当前文件作用：把主题采集结果归档为 sources JSON 并生成中文日报。"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import datetime
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Iterable


@dataclass(frozen=True)
class SourceItem:
    """日报来源条目。

    :param title: 来源标题。
    :param url: 来源 URL。
    :param source_type: 来源类型，例如 github、paper、blog、official、hn。
    :param published_at: 来源发布时间。
    :param fetched_at: 抓取时间。
    :param score: 可信度或相关性评分。
    :param popularity_score: 标准化热度分，范围 0-1。
    :param popularity_signals: 形成热度分的来源侧信号。
    :param tags: 标签。
    :param summary_zh: 中文摘要。
    :param raw_path: 原始快照相对路径。
    """

    title: str
    url: str
    source_type: str
    published_at: str
    fetched_at: str
    score: float
    tags: tuple[str, ...]
    summary_zh: str
    raw_path: str = ""
    popularity_score: float = 0.0
    popularity_signals: dict[str, object] = field(default_factory=dict)


@dataclass(frozen=True)
class DailyReportPaths:
    """日报输出路径。

    :param daily_path: Markdown 日报路径。
    :param sources_path: sources JSON 路径。
    """

    daily_path: Path
    sources_path: Path


def write_daily_report(
    knowledge_root: Path | str,
    *,
    topic: str,
    date: str,
    items: Iterable[SourceItem],
    failed_sources: Iterable[dict[str, str]] | None = None,
) -> DailyReportPaths:
    """写入主题日报和 sources JSON。

    :param knowledge_root: 知识库根目录。
    :param topic: 主题名称。
    :param date: 日期，格式 `YYYY-MM-DD`。
    :param items: 采集来源条目。
    :param failed_sources: 单来源采集失败记录。
    :return: 输出文件路径。
    """

    root = Path(knowledge_root)
    topic_slug = topic.strip().lower().replace(" ", "-")
    daily_dir = root / "daily" / topic_slug
    daily_dir.mkdir(parents=True, exist_ok=True)
    seen_urls = _seen_urls_from_previous_sources(daily_dir, date)
    item_list = sorted(
        list(items),
        key=lambda item: (-daily_final_score(item, report_date=date, seen_urls=seen_urls), item.title.lower()),
    )

    sources_path = daily_dir / f"sources-{date}.json"
    daily_path = daily_dir / f"{date}.md"
    failed_source_list = list(failed_sources or [])
    sources_payload = {
        "topic": topic,
        "date": date,
        "items": [
            {
                **asdict(item),
                "tags": list(item.tags),
                "final_score": daily_final_score(item, report_date=date, seen_urls=seen_urls),
                "seen_in_recent_daily": item.url in seen_urls,
            }
            for item in item_list
        ],
        "failed_sources": failed_source_list,
    }
    sources_path.write_text(json.dumps(sources_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    daily_path.write_text(_render_daily_markdown(topic, date, item_list, failed_source_list, seen_urls), encoding="utf-8")
    return DailyReportPaths(daily_path=daily_path, sources_path=sources_path)


def load_source_items(sources_path: Path | str) -> list[SourceItem]:
    """读取 sources JSON。

    :param sources_path: sources JSON 路径。
    :return: 来源条目列表。
    """

    payload = json.loads(Path(sources_path).read_text(encoding="utf-8"))
    return [
        SourceItem(
            title=item["title"],
            url=item["url"],
            source_type=item["source_type"],
            published_at=item.get("published_at", ""),
            fetched_at=item.get("fetched_at", ""),
            score=float(item.get("score", 0)),
            tags=tuple(item.get("tags", [])),
            summary_zh=item.get("summary_zh", ""),
            raw_path=item.get("raw_path", ""),
            popularity_score=float(item.get("popularity_score", 0)),
            popularity_signals=dict(item.get("popularity_signals", {})),
        )
        for item in payload.get("items", [])
    ]


def daily_final_score(
    item: SourceItem,
    *,
    report_date: str = "",
    seen_urls: set[str] | None = None,
) -> float:
    """计算日报展示排序分。

    :param item: 日报来源条目。
    :return: 0-1 范围内的综合排序分。
    """

    relevance_score = _clamp01(item.score)
    popularity_score = _clamp01(item.popularity_score)
    freshness_score = _freshness_score(item.published_at, report_date)
    source_trust_score = {
        "official": 1.0,
        "github": 0.85,
        "paper": 0.8,
        "arxiv": 0.8,
        "hn": 0.45,
        "blog": 0.55,
    }.get(item.source_type, 0.5)
    duplicate_penalty = 0.2 if item.url and item.url in (seen_urls or set()) else 0.0
    return round(
        relevance_score * 0.45
        + popularity_score * 0.35
        + freshness_score * 0.15
        + source_trust_score * 0.05
        - duplicate_penalty,
        4,
    )


def _render_daily_markdown(
    topic: str,
    date: str,
    items: list[SourceItem],
    failed_sources: list[dict[str, str]],
    seen_urls: set[str],
) -> str:
    lines = [
        f"# {topic} 技术日报 {date}",
        "",
        "## 摘要",
        "",
        f"- 本日报共归档 {len(items)} 条来源。",
        "- 日报是候选素材，不直接等同于长期知识卡片。",
        "",
        "## 来源条目",
        "",
    ]
    for index, item in enumerate(items, start=1):
        tag_text = ", ".join(item.tags) if item.tags else "未标注"
        lines.extend(
            [
                f"### {index}. {item.title}",
                "",
                f"- 类型：{item.source_type}",
                f"- 评分：{item.score:.2f}",
                f"- 综合排序分：{daily_final_score(item, report_date=date, seen_urls=seen_urls):.2f}",
                f"- 热度评分：{item.popularity_score:.2f}",
                f"- 热度信号：{_format_popularity_signals(item.popularity_signals)}",
                f"- 近期重复：{'是' if item.url in seen_urls else '否'}",
                f"- 标签：{tag_text}",
                f"- 发布时间：{item.published_at}",
                f"- 来源：{item.url}",
                f"- 原始快照：{item.raw_path or '未保存'}",
                "",
                item.summary_zh or "暂无摘要。",
                "",
            ]
        )
    lines.extend(["## 失败来源", "", "- 单源失败不阻断整份日报生成；失败源会记录在这里，后续可重试或更换来源。"])
    if failed_sources:
        for failure in failed_sources:
            lines.append(f"- {failure.get('source', 'unknown')}：{failure.get('error', '')}")
    else:
        lines.append("- 无。")
    lines.append("")
    return "\n".join(lines)


def _clamp01(value: float) -> float:
    return max(0.0, min(1.0, float(value)))


def _freshness_score(published_at: str, report_date: str) -> float:
    published = _parse_date(published_at)
    report = _parse_date(report_date)
    if published is None:
        return 0.5
    if report is None:
        return 1.0
    age_days = max((report - published).days, 0)
    if age_days <= 1:
        return 1.0
    if age_days <= 7:
        return 0.9
    if age_days <= 30:
        return 0.65
    if age_days <= 90:
        return 0.35
    return 0.0


def _parse_date(value: str):
    raw = value.strip()
    if not raw:
        return None
    try:
        return datetime.fromisoformat(raw.replace("Z", "+00:00")).date()
    except ValueError:
        pass
    try:
        return parsedate_to_datetime(raw).date()
    except (TypeError, ValueError, IndexError, OverflowError):
        return None


def _seen_urls_from_previous_sources(daily_dir: Path, date: str) -> set[str]:
    seen_urls: set[str] = set()
    for sources_path in daily_dir.glob("sources-*.json"):
        if sources_path.name == f"sources-{date}.json":
            continue
        try:
            payload = json.loads(sources_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        for item in payload.get("items", []):
            url = str(item.get("url", "")).strip()
            if url:
                seen_urls.add(url)
    return seen_urls


def _format_popularity_signals(signals: dict[str, object]) -> str:
    if not signals:
        return "未提供"
    return ", ".join(f"{key}={value}" for key, value in signals.items())
