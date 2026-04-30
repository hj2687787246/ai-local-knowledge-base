"""当前文件作用：采集 Hacker News 讨论并标准化为日报来源条目。"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from urllib.parse import quote

from ai_local_knowledge_base.collectors.daily import SourceItem
from ai_local_knowledge_base.collectors.http import fetch_text


def collect_hn_hits(
    topic: str,
    *,
    fetched_at: str | None = None,
    limit: int = 10,
    timeout: int = 20,
) -> list[SourceItem]:
    """按主题采集 HN Algolia 搜索结果。

    :param topic: 搜索主题。
    :param fetched_at: 抓取时间。
    :param limit: 返回数量上限。
    :param timeout: HTTP 超时秒数。
    :return: 来源条目列表。
    """

    url = f"https://hn.algolia.com/api/v1/search_by_date?query={quote(topic)}&tags=story&hitsPerPage={limit}"
    return parse_hn_hits(fetch_text(url, timeout=timeout), topic=topic, fetched_at=fetched_at or _now())


def parse_hn_hits(payload_text: str, *, topic: str, fetched_at: str) -> list[SourceItem]:
    """解析 HN Algolia JSON。

    :param payload_text: JSON 文本。
    :param topic: 主题。
    :param fetched_at: 抓取时间。
    :return: 来源条目列表。
    """

    payload = json.loads(payload_text)
    items: list[SourceItem] = []
    for hit in payload.get("hits", []):
        title = hit.get("title") or hit.get("story_title") or ""
        url = hit.get("url") or f"https://news.ycombinator.com/item?id={hit.get('objectID', '')}"
        points = int(hit.get("points") or 0)
        comments = int(hit.get("num_comments") or 0)
        items.append(
            SourceItem(
                title=title,
                url=url,
                source_type="hn",
                published_at=hit.get("created_at", ""),
                fetched_at=fetched_at,
                score=min(1.0, 0.45 + points / 200),
                tags=_topic_tags(topic),
                summary_zh=f"HN 工程讨论线索，points={points}，只作为低可信热点参考。",
                raw_path="",
                popularity_score=_hn_popularity_score(points=points, comments=comments),
                popularity_signals={"points": points, "comments": comments},
            )
        )
    return items


def _hn_popularity_score(*, points: int, comments: int) -> float:
    point_score = min(1.0, max(points, 0) / 500)
    comment_score = min(1.0, max(comments, 0) / 200)
    return round(point_score * 0.7 + comment_score * 0.3, 4)


def _topic_tags(topic: str) -> tuple[str, ...]:
    return tuple(part for part in topic.lower().replace("-", " ").split() if part)


def _now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
