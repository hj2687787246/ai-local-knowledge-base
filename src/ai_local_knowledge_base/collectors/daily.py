"""当前文件作用：把主题采集结果归档为 sources JSON 并生成中文日报。"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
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
) -> DailyReportPaths:
    """写入主题日报和 sources JSON。

    :param knowledge_root: 知识库根目录。
    :param topic: 主题名称。
    :param date: 日期，格式 `YYYY-MM-DD`。
    :param items: 采集来源条目。
    :return: 输出文件路径。
    """

    root = Path(knowledge_root)
    topic_slug = topic.strip().lower().replace(" ", "-")
    daily_dir = root / "daily" / topic_slug
    daily_dir.mkdir(parents=True, exist_ok=True)
    item_list = sorted(list(items), key=lambda item: (-item.score, item.title.lower()))

    sources_path = daily_dir / f"sources-{date}.json"
    daily_path = daily_dir / f"{date}.md"
    sources_payload = {
        "topic": topic,
        "date": date,
        "items": [
            {
                **asdict(item),
                "tags": list(item.tags),
            }
            for item in item_list
        ],
    }
    sources_path.write_text(json.dumps(sources_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    daily_path.write_text(_render_daily_markdown(topic, date, item_list), encoding="utf-8")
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
        )
        for item in payload.get("items", [])
    ]


def _render_daily_markdown(topic: str, date: str, items: list[SourceItem]) -> str:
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
                f"- 标签：{tag_text}",
                f"- 发布时间：{item.published_at}",
                f"- 来源：{item.url}",
                f"- 原始快照：{item.raw_path or '未保存'}",
                "",
                item.summary_zh or "暂无摘要。",
                "",
            ]
        )
    return "\n".join(lines)

