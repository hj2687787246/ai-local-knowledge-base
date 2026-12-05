"""当前文件作用：采集官方文档 RSS/Atom 更新并标准化为日报来源条目。"""

from __future__ import annotations

from datetime import datetime, timezone
from xml.etree import ElementTree
from urllib.parse import urlparse

from ai_local_knowledge_base.collectors.daily import SourceItem
from ai_local_knowledge_base.collectors.http import fetch_text


def collect_rss_items(
    url: str,
    *,
    topic: str,
    fetched_at: str | None = None,
    timeout: int = 20,
) -> list[SourceItem]:
    """采集官方 RSS/Atom 文档更新。

    :param url: RSS/Atom 地址。
    :param topic: 主题。
    :param fetched_at: 抓取时间。
    :param timeout: HTTP 超时秒数。
    :return: 来源条目列表。
    """

    return parse_rss_items(fetch_text(url, timeout=timeout), topic=topic, fetched_at=fetched_at or _now())


def parse_rss_items(payload_text: str, *, topic: str, fetched_at: str) -> list[SourceItem]:
    """解析 RSS/Atom 文本。

    :param payload_text: XML 文本。
    :param topic: 主题。
    :param fetched_at: 抓取时间。
    :return: 来源条目列表。
    """

    root = ElementTree.fromstring(payload_text)
    items: list[SourceItem] = []
    for item in root.findall(".//item"):
        link = _child_text(item, "link")
        title = _title_or_link_slug(_child_text(item, "title"), link)
        description = _child_text(item, "description")
        items.append(
            SourceItem(
                title=title,
                url=link,
                source_type="official",
                published_at=_child_text(item, "pubDate"),
                fetched_at=fetched_at,
                score=0.9,
                tags=_topic_tags(topic),
                summary_zh=f"{description} 官方来源，适合作为 API 和规则用法主要依据。",
                raw_path="",
                popularity_score=0.65,
                popularity_signals={
                    "source_type": "official",
                    "published_at": _child_text(item, "pubDate"),
                    "title_relevance": _text_relevance(title, topic),
                },
            )
        )
    if items:
        return items

    namespace = {"atom": "http://www.w3.org/2005/Atom"}
    for entry in root.findall(".//atom:entry", namespace):
        link = ""
        link_node = entry.find("atom:link", namespace)
        if link_node is not None:
            link = link_node.attrib.get("href", "")
        title = _title_or_link_slug(_child_text_ns(entry, "title", namespace), link)
        items.append(
            SourceItem(
                title=title,
                url=link,
                source_type="official",
                published_at=_child_text_ns(entry, "updated", namespace),
                fetched_at=fetched_at,
                score=0.9,
                tags=_topic_tags(topic),
                summary_zh=f"{_child_text_ns(entry, 'summary', namespace)} 官方来源，编码前优先采用。",
                raw_path="",
                popularity_score=0.65,
                popularity_signals={
                    "source_type": "official",
                    "updated_at": _child_text_ns(entry, "updated", namespace),
                    "title_relevance": _text_relevance(title, topic),
                },
            )
        )
    return items


def _child_text(item: ElementTree.Element, name: str) -> str:
    child = item.find(name)
    return (child.text or "").strip() if child is not None else ""


def _child_text_ns(item: ElementTree.Element, name: str, namespace: dict[str, str]) -> str:
    child = item.find(f"atom:{name}", namespace)
    return (child.text or "").strip() if child is not None else ""


def _topic_tags(topic: str) -> tuple[str, ...]:
    return tuple(part for part in topic.lower().replace("-", " ").split() if part)


def _text_relevance(text: str, topic: str) -> float:
    words = _topic_tags(topic)
    if not words:
        return 0.0
    lowered = text.lower()
    matched = sum(1 for word in words if word in lowered)
    return round(matched / len(words), 4)


def _title_or_link_slug(title: str, link: str) -> str:
    cleaned = title.strip()
    if cleaned:
        return cleaned
    slug = urlparse(link).path.rstrip("/").split("/")[-1]
    return slug.replace("-", " ").replace("_", " ").strip() or link


def _now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
