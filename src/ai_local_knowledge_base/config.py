"""当前文件作用：加载本地工程知识库运行配置。"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class IndexConfig:
    """索引相关配置。

    :param manifest_dir: manifest 输出目录。
    :param sqlite_dir: SQLite 索引输出目录。
    :param chunker_version: Markdown 切块策略版本。
    """

    manifest_dir: Path
    sqlite_dir: Path
    chunker_version: str


@dataclass(frozen=True)
class RetrievalConfig:
    """检索相关配置。

    :param top_k: 默认主结果条数。
    :param context_k: 默认候选上下文条数，用于给 Codex 暴露更多相关资料。
    :param require_source: 是否要求结果携带来源。
    :param require_updated_at: 是否要求结果携带更新时间。
    :param rerank_enabled: 是否启用重排。
    """

    top_k: int
    context_k: int
    require_source: bool
    require_updated_at: bool
    rerank_enabled: bool


@dataclass(frozen=True)
class CollectorConfig:
    """采集器相关配置。

    :param enabled_sources: 启用来源。
    :param official_rss: 官方文档 RSS/Atom 地址列表。
    :param collection_topics: 每日维护默认轮转采集主题。
    :param default_limit: 单来源默认条数上限。
    :param timeout_seconds: HTTP 超时秒数。
    :param rate_limit_seconds: 来源之间等待秒数。
    :param continue_on_failure: 单来源失败时是否继续。
    """

    enabled_sources: tuple[str, ...]
    official_rss: tuple[str, ...]
    collection_topics: tuple[str, ...]
    default_limit: int
    timeout_seconds: int
    rate_limit_seconds: float
    continue_on_failure: bool


@dataclass(frozen=True)
class NotificationConfig:
    """通知相关配置。

    :param email_enabled: 是否允许真实发送邮件。
    :param smtp_host: SMTP 主机。
    :param smtp_port: SMTP 端口。
    :param smtp_username: SMTP 用户名。
    :param smtp_password_env: 保存 SMTP 密码的环境变量名。
    :param email_from: 发件人。
    :param email_to: 收件人列表。
    :param use_tls: 是否启用 STARTTLS。
    :param dry_run: 默认是否只生成预览。
    :param summarizer_enabled: 是否启用邮件发送前的中文总结。
    :param summarizer_provider: 总结器类型；邮件总结主链路使用 xiaomi_mimo_chat。
    :param summarizer_command: 保留字段，当前运行主链路不调用本地 CLI。
    :param summarizer_timeout_seconds: 总结超时秒数。
    :param summarizer_top_k: 送入总结器的来源条数上限。
    :param summarizer_fallback_provider: 保留字段，模型总结失败时直接退回规则摘要。
    :param summarizer_model: OpenAI-compatible 聊天模型名。
    :param summarizer_api_base: OpenAI-compatible API base。
    :param summarizer_api_key_env: OpenAI-compatible API Key 环境变量名。
    """

    email_enabled: bool
    smtp_host: str
    smtp_port: int
    smtp_username: str
    smtp_password_env: str
    email_from: str
    email_to: tuple[str, ...]
    use_tls: bool
    dry_run: bool
    summarizer_enabled: bool = False
    summarizer_provider: str = "xiaomi_mimo_chat"
    summarizer_command: str = "codex"
    summarizer_timeout_seconds: int = 120
    summarizer_top_k: int = 5
    summarizer_fallback_provider: str = "none"
    summarizer_model: str = "mimo-v2.5-pro"
    summarizer_api_base: str = "https://token-plan-cn.xiaomimimo.com/v1"
    summarizer_api_key_env: str = "MIMO_API_KEY"


@dataclass(frozen=True)
class AppConfig:
    """应用运行配置。

    :param knowledge_root: Markdown 知识库根目录。
    :param index: 索引配置。
    :param retrieval: 检索配置。
    :param collectors: 采集器配置。
    :param notifications: 通知配置。
    :param exclude_patterns: 扫描时排除的路径模式。
    """

    knowledge_root: Path
    index: IndexConfig
    retrieval: RetrievalConfig
    collectors: CollectorConfig
    notifications: NotificationConfig
    exclude_patterns: tuple[str, ...]


def load_config(config_path: Path | str) -> AppConfig:
    """从 YAML 子集配置文件加载运行配置。

    :param config_path: 配置文件路径。
    :return: AppConfig。
    """

    raw = _parse_simple_yaml(Path(config_path).read_text(encoding="utf-8"))
    index = raw.get("index", {})
    retrieval = raw.get("retrieval", {})
    collectors = raw.get("collectors", {})
    notifications = raw.get("notifications", {})
    return AppConfig(
        knowledge_root=Path(str(raw["knowledge_root"])),
        index=IndexConfig(
            manifest_dir=Path(str(index["manifest_dir"])),
            sqlite_dir=Path(str(index["sqlite_dir"])),
            chunker_version=str(index["chunker_version"]),
        ),
        retrieval=RetrievalConfig(
            top_k=int(retrieval.get("top_k", 5)),
            context_k=int(retrieval.get("context_k", 20)),
            require_source=bool(retrieval.get("require_source", True)),
            require_updated_at=bool(retrieval.get("require_updated_at", True)),
            rerank_enabled=bool(retrieval.get("rerank_enabled", True)),
        ),
        collectors=CollectorConfig(
            enabled_sources=_parse_csv_tuple(collectors.get("enabled_sources", "github,arxiv,hn")),
            official_rss=_parse_csv_tuple(collectors.get("official_rss", "")),
            collection_topics=_parse_csv_tuple(collectors.get("collection_topics", "agent rag")),
            default_limit=int(collectors.get("default_limit", 10)),
            timeout_seconds=int(collectors.get("timeout_seconds", 20)),
            rate_limit_seconds=float(collectors.get("rate_limit_seconds", 0)),
            continue_on_failure=bool(collectors.get("continue_on_failure", True)),
        ),
        notifications=NotificationConfig(
            email_enabled=bool(notifications.get("email_enabled", False)),
            smtp_host=str(notifications.get("smtp_host", "")),
            smtp_port=int(notifications.get("smtp_port", 587)),
            smtp_username=str(notifications.get("smtp_username", "")),
            smtp_password_env=str(notifications.get("smtp_password_env", "AI_KB_SMTP_PASSWORD")),
            email_from=str(notifications.get("email_from", "")),
            email_to=_parse_csv_tuple(notifications.get("email_to", "")),
            use_tls=bool(notifications.get("use_tls", True)),
            dry_run=bool(notifications.get("dry_run", True)),
            summarizer_enabled=bool(notifications.get("summarizer_enabled", False)),
            summarizer_provider=str(notifications.get("summarizer_provider", "xiaomi_mimo_chat")),
            summarizer_command=str(notifications.get("summarizer_command", "codex")),
            summarizer_timeout_seconds=int(notifications.get("summarizer_timeout_seconds", 120)),
            summarizer_top_k=int(notifications.get("summarizer_top_k", 5)),
            summarizer_fallback_provider=str(notifications.get("summarizer_fallback_provider", "none")),
            summarizer_model=str(notifications.get("summarizer_model", "mimo-v2.5-pro")),
            summarizer_api_base=str(notifications.get("summarizer_api_base", "https://token-plan-cn.xiaomimimo.com/v1")),
            summarizer_api_key_env=str(notifications.get("summarizer_api_key_env", "MIMO_API_KEY")),
        ),
        exclude_patterns=tuple(str(pattern) for pattern in raw.get("exclude_patterns", [])),
    )


def _parse_simple_yaml(text: str) -> dict[str, Any]:
    """解析项目配置使用的 YAML 子集。

    :param text: YAML 文本。
    :return: 字典结构。
    """

    root: dict[str, Any] = {}
    current_section: str | None = None
    current_list: str | None = None

    for raw_line in text.splitlines():
        line = raw_line.split("#", 1)[0].rstrip()
        if not line.strip():
            continue

        if not raw_line.startswith(" "):
            current_section = None
            current_list = None
            if line.endswith(":"):
                key = line[:-1].strip()
                root[key] = {}
                current_section = key
                continue
            key, value = _split_key_value(line)
            if value == "":
                root[key] = []
                current_list = key
            else:
                root[key] = _parse_scalar(value)
            continue

        stripped = line.strip()
        if stripped.startswith("- "):
            if current_list is None:
                if current_section is None:
                    raise ValueError(f"List item without list key: {raw_line}")
                section = root.setdefault(current_section, [])
                if section == {}:
                    root[current_section] = []
                    section = root[current_section]
                if not isinstance(section, list):
                    raise ValueError(f"Section is not a list: {current_section}")
                section.append(_parse_scalar(stripped[2:].strip()))
            else:
                root[current_list].append(_parse_scalar(stripped[2:].strip()))
            continue

        if current_section is None:
            raise ValueError(f"Nested key without section: {raw_line}")
        key, value = _split_key_value(stripped)
        section_dict = root.setdefault(current_section, {})
        if not isinstance(section_dict, dict):
            raise ValueError(f"Section is not a mapping: {current_section}")
        section_dict[key] = _parse_scalar(value)

    return root


def _split_key_value(line: str) -> tuple[str, str]:
    if ":" not in line:
        raise ValueError(f"Invalid config line: {line}")
    key, value = line.split(":", 1)
    return key.strip(), value.strip()


def _parse_scalar(raw_value: str) -> object:
    value = raw_value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
        return value[1:-1]
    lowered = value.lower()
    if lowered == "true":
        return True
    if lowered == "false":
        return False
    try:
        return int(value)
    except ValueError:
        try:
            return float(value)
        except ValueError:
            return value


def _parse_csv_tuple(value: object) -> tuple[str, ...]:
    if isinstance(value, list):
        return tuple(str(item).strip() for item in value if str(item).strip())
    return tuple(item.strip() for item in str(value).split(",") if item.strip())
