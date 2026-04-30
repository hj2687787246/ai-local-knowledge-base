"""当前文件作用：采集 arXiv 主题论文并标准化为日报来源条目。"""

from __future__ import annotations

from datetime import datetime, timezone
from urllib.parse import quote
from xml.etree import ElementTree

from ai_local_knowledge_base.collectors.daily import SourceItem
from ai_local_knowledge_base.collectors.http import fetch_text


ATOM_NS = {"atom": "http://www.w3.org/2005/Atom"}


def collect_arxiv_entries(
    topic: str,
    *,
    fetched_at: str | None = None,
    limit: int = 10,
    timeout: int = 20,
) -> list[SourceItem]:
    """按主题采集 arXiv 条目。

    :param topic: 搜索主题。
    :param fetched_at: 抓取时间。
    :param limit: 返回数量上限。
    :param timeout: HTTP 超时秒数。
    :return: 来源条目列表。
    """

    url = (
        "https://export.arxiv.org/api/query?"
        f"search_query=all:{quote(topic)}&start=0&max_results={limit}&sortBy=submittedDate&sortOrder=descending"
    )
    return parse_arxiv_entries(fetch_text(url, timeout=timeout), topic=topic, fetched_at=fetched_at or _now())


def parse_arxiv_entries(payload_text: str, *, topic: str, fetched_at: str) -> list[SourceItem]:
    """解析 arXiv Atom XML。

    :param payload_text: Atom XML 文本。
    :param topic: 主题。
    :param fetched_at: 抓取时间。
    :return: 来源条目列表。
    """

    root = ElementTree.fromstring(payload_text)
    items: list[SourceItem] = []
    for entry in root.findall("atom:entry", ATOM_NS):
        title = _entry_text(entry, "title")
        summary = " ".join(_entry_text(entry, "summary").split())
        items.append(
            SourceItem(
                title=title,
                url=_entry_text(entry, "id"),
                source_type="paper",
                published_at=_entry_text(entry, "updated"),
                fetched_at=fetched_at,
                score=0.78,
                tags=_topic_tags(topic),
                summary_zh=f"{summary} 论文条目，编码前需再判断工程可落地性。",
                raw_path="",
                popularity_score=0.45,
                popularity_signals={
                    "published_at": _entry_text(entry, "updated"),
                    "title_relevance": _title_relevance(title, topic),
                    "abstract_relevance": _title_relevance(summary, topic),
                },
            )
        )
    return items


def _entry_text(entry: ElementTree.Element, name: str) -> str:
    child = entry.find(f"atom:{name}", ATOM_NS)
    return (child.text or "").strip() if child is not None else ""


def _topic_tags(topic: str) -> tuple[str, ...]:
    return tuple(part for part in topic.lower().replace("-", " ").split() if part)


def _title_relevance(text: str, topic: str) -> float:
    words = _topic_tags(topic)
    if not words:
        return 0.0
    lowered = text.lower()
    matched = sum(1 for word in words if word in lowered)
    return round(matched / len(words), 4)


def _now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
