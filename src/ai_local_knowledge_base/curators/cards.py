"""当前文件作用：把日报来源升级为候选知识卡片。"""

from __future__ import annotations

import re
from pathlib import Path

from ai_local_knowledge_base.collectors.daily import load_source_items


def promote_sources_to_candidate_cards(
    knowledge_root: Path | str,
    sources_path: Path | str,
    *,
    topic: str,
) -> list[Path]:
    """把 sources JSON 中的条目升级为候选知识卡片。

    :param knowledge_root: 知识库根目录。
    :param sources_path: sources JSON 路径。
    :param topic: 主题名称。
    :return: 候选卡片路径列表。
    """

    root = Path(knowledge_root)
    topic_slug = _slugify(topic)
    cards_dir = root / "cards" / topic_slug
    cards_dir.mkdir(parents=True, exist_ok=True)

    paths: list[Path] = []
    for item in load_source_items(sources_path):
        card_path = candidate_card_path(root, topic=topic, title=item.title)
        card_path.write_text(_render_candidate_card(item_title=item.title, topic=topic, item=item), encoding="utf-8")
        paths.append(card_path)
    return paths


def candidate_card_path(knowledge_root: Path | str, *, topic: str, title: str) -> Path:
    """计算来源条目自动沉淀后的候选知识卡片路径。

    :param knowledge_root: 知识库根目录。
    :param topic: 主题名称。
    :param title: 来源标题。
    :return: 候选知识卡片路径。
    """

    root = Path(knowledge_root)
    return root / "cards" / _slugify(topic) / f"candidate-{_slugify(title)}.md"


def _render_candidate_card(*, item_title: str, topic: str, item: object) -> str:
    tags = getattr(item, "tags")
    tag_text = ", ".join(tags)
    return "\n".join(
        [
            "---",
            "schema_version: ai-local-kb-card-v1",
            f"title: {item_title}",
            "status: candidate",
            f"tags: [{tag_text}]",
            f"source_type: {getattr(item, 'source_type')}",
            f"source_url: {getattr(item, 'url')}",
            f"updated_at: {getattr(item, 'fetched_at')}",
            "confidence: medium",
            "freshness: check-before-implementation",
            "applies_to: topic-research",
            "---",
            "",
            f"# {item_title}",
            "",
            "## 适用场景",
            "",
            f"- 与 `{topic}` 相关的工程方案评估或实现前调研。",
            "",
            "## 推荐做法",
            "",
            f"- 候选结论：{getattr(item, 'summary_zh')}",
            "- 入库前需要人工或主控 AI 复核，不直接作为长期知识使用。",
            "",
            "## 参考实现",
            "",
            f"- 来源：{getattr(item, 'url')}",
            "",
            "## 常见坑",
            "",
            "- 日报素材可信度低于已审核知识卡片，编码前需要再核对官方文档或当前项目代码。",
            "",
            "## 来源",
            "",
            f"- {getattr(item, 'title')}：{getattr(item, 'url')}",
            "",
        ]
    )


def _slugify(text: str) -> str:
    lowered = text.strip().lower()
    slug = re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "-", lowered).strip("-")
    return slug or "untitled"
