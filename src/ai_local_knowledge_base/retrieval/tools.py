"""当前文件作用：提供 MCP/CLI 共用的只读知识库辅助工具。"""

from __future__ import annotations

from pathlib import Path

from ai_local_knowledge_base.retrieval.search import search_kb


def latest_daily(knowledge_root: Path | str, topic: str, *, days: int = 7) -> list[dict[str, str]]:
    """列出最近的主题日报。

    :param knowledge_root: 知识库根目录。
    :param topic: 主题名称。
    :param days: 返回日报数量上限。
    :return: 日报路径列表。
    """

    root = Path(knowledge_root).resolve()
    topic_slug = topic.strip().lower().replace(" ", "-")
    daily_dir = root / "daily" / topic_slug
    if not daily_dir.is_dir():
        return []
    reports = sorted(daily_dir.glob("*.md"), key=lambda path: path.name, reverse=True)[:days]
    return [
        {
            "date": path.stem,
            "relative_path": path.relative_to(root).as_posix(),
            "path": str(path),
        }
        for path in reports
    ]


def find_related_projects(knowledge_root: Path | str, topic: str, *, top_k: int = 5) -> list[dict[str, object]]:
    """查找与主题相关的项目经验或开源实现笔记。

    :param knowledge_root: 知识库根目录。
    :param topic: 搜索主题。
    :param top_k: 返回数量。
    :return: 项目相关结果。
    """

    project_prefixes = ("examples/", "project-notes/")
    results = search_kb(knowledge_root, topic, top_k=max(top_k * 3, top_k))
    filtered = [result for result in results if result.relative_path.startswith(project_prefixes)]
    if not filtered:
        filtered = results
    return [
        {
            "relative_path": result.relative_path,
            "title": result.title,
            "excerpt": result.excerpt,
            "source": result.source,
            "updated_at": result.updated_at,
            "confidence": result.confidence,
            "score": result.score,
        }
        for result in filtered[:top_k]
    ]

