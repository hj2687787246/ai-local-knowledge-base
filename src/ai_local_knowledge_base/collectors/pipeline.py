"""当前文件作用：按配置编排多来源采集，并记录单源失败。"""

from __future__ import annotations

from dataclasses import dataclass
import inspect
import time
from typing import Callable, Mapping

from ai_local_knowledge_base.collectors.daily import SourceItem


Collector = Callable[..., list[SourceItem]]


@dataclass(frozen=True)
class CollectorPolicy:
    """采集策略。

    :param enabled_sources: 启用的来源名称。
    :param default_limit: 每个来源最多接收多少条。
    :param timeout_seconds: 单来源 HTTP 超时时间，传给支持该参数的采集器。
    :param rate_limit_seconds: 来源之间等待秒数，用于低频限流。
    :param continue_on_failure: 单来源失败时是否继续处理其他来源。
    """

    enabled_sources: tuple[str, ...] = ("github", "arxiv", "hn")
    default_limit: int = 10
    timeout_seconds: int = 20
    rate_limit_seconds: float = 0.0
    continue_on_failure: bool = True


@dataclass(frozen=True)
class CollectionReport:
    """多来源采集结果。

    :param items: 成功采集并限量后的来源条目。
    :param failed_sources: 失败来源和错误信息。
    """

    items: list[SourceItem]
    failed_sources: list[dict[str, str]]


def collect_topic_sources(
    topic: str,
    *,
    policy: CollectorPolicy,
    collectors: Mapping[str, Collector],
) -> CollectionReport:
    """按策略执行主题采集。

    :param topic: 采集主题。
    :param policy: 采集限量和失败策略。
    :param collectors: 来源名称到采集函数的映射。
    :return: 成功条目和失败记录。
    """

    items: list[SourceItem] = []
    failed_sources: list[dict[str, str]] = []
    for source in policy.enabled_sources:
        collector = collectors.get(source)
        if collector is None:
            failed_sources.append({"source": source, "error": "collector not configured"})
            if not policy.continue_on_failure:
                break
            continue
        try:
            source_items = _call_collector(collector, topic, policy)
            items.extend(source_items[: policy.default_limit])
        except Exception as exc:
            failed_sources.append({"source": source, "error": str(exc)})
            if not policy.continue_on_failure:
                break
        if policy.rate_limit_seconds > 0:
            time.sleep(policy.rate_limit_seconds)
    return CollectionReport(items=items, failed_sources=failed_sources)


def _call_collector(collector: Collector, topic: str, policy: CollectorPolicy) -> list[SourceItem]:
    parameters = inspect.signature(collector).parameters
    kwargs: dict[str, object] = {"limit": policy.default_limit}
    if "timeout" in parameters:
        kwargs["timeout"] = policy.timeout_seconds
    return collector(topic, **kwargs)
