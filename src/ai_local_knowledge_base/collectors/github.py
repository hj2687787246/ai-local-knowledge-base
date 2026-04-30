"""当前文件作用：采集 GitHub 搜索结果并标准化为日报来源条目。"""

from __future__ import annotations

import json
import math
from datetime import datetime, timezone
from urllib.parse import quote

from ai_local_knowledge_base.collectors.daily import SourceItem
from ai_local_knowledge_base.collectors.http import fetch_text


def collect_github_repositories(
    topic: str,
    *,
    fetched_at: str | None = None,
    limit: int = 10,
    timeout: int = 20,
) -> list[SourceItem]:
    """按主题采集 GitHub 仓库搜索结果。

    :param topic: 搜索主题。
    :param fetched_at: 抓取时间。
    :param limit: 返回数量上限。
    :param timeout: HTTP 超时秒数。
    :return: 标准化来源条目。
    """

    query = quote(f"{topic} in:name,description,readme")
    url = f"https://api.github.com/search/repositories?q={query}&sort=updated&order=desc&per_page={limit}"
    return parse_github_repositories(fetch_text(url, timeout=timeout), topic=topic, fetched_at=fetched_at or _now())


def parse_github_repositories(payload_text: str, *, topic: str, fetched_at: str) -> list[SourceItem]:
    """解析 GitHub search repositories JSON。

    :param payload_text: GitHub JSON 文本。
    :param topic: 主题。
    :param fetched_at: 抓取时间。
    :return: 来源条目列表。
    """

    payload = json.loads(payload_text)
    items: list[SourceItem] = []
    for item in payload.get("items", []):
        stars = int(item.get("stargazers_count", 0))
        forks = int(item.get("forks_count", 0))
        description = item.get("description") or ""
        tags = tuple(item.get("topics") or _topic_tags(topic))
        popularity_signals = {
            "stars": stars,
            "forks": forks,
            "updated_at": item.get("updated_at", ""),
            "pushed_at": item.get("pushed_at", ""),
        }
        items.append(
            SourceItem(
                title=item.get("full_name", ""),
                url=item.get("html_url", ""),
                source_type="github",
                published_at=item.get("updated_at", ""),
                fetched_at=fetched_at,
                score=min(1.0, 0.55 + stars / 1000),
                tags=tags,
                summary_zh=f"{description} GitHub stars={stars}，可作为工程实现线索。",
                raw_path="",
                popularity_score=_github_popularity_score(stars=stars, forks=forks, pushed_at=item.get("pushed_at", "")),
                popularity_signals=popularity_signals,
            )
        )
    return items


def _github_popularity_score(*, stars: int, forks: int, pushed_at: str) -> float:
    star_score = min(1.0, math.log10(max(stars, 0) + 1) / 4)
    fork_score = min(1.0, max(forks, 0) / 500)
    update_score = 1.0 if pushed_at else 0.0
    return round(star_score * 0.7 + fork_score * 0.2 + update_score * 0.1, 4)


def _topic_tags(topic: str) -> tuple[str, ...]:
    return tuple(part for part in topic.lower().replace("-", " ").split() if part)


def _now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
