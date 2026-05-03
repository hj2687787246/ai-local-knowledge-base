"""当前文件作用：扫描 Markdown 知识资产并生成可重建索引所需的 manifest 记录。"""

from __future__ import annotations

import fnmatch
import hashlib
import json
from dataclasses import asdict
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, Sequence


DEFAULT_EXCLUDE_PATTERNS: tuple[str, ...] = (
    ".git/**",
    "node_modules/**",
    "**/.env",
    "**/.env.*",
    "**/*secret*",
    "**/*credential*",
    "**/*.key",
    "**/*.pem",
    "**/dist/**",
    "**/build/**",
    "**/.venv/**",
    "**/__pycache__/**",
)

MANIFEST_SCHEMA_VERSION = "ai-local-kb-manifest-v1"


@dataclass(frozen=True)
class ManifestRecord:
    """单个 Markdown 文件的索引状态记录。

    :param relative_path: 相对知识库根目录的 POSIX 路径。
    :param sha256: 当前文件内容哈希。
    :param indexed_at: 生成记录的 ISO 时间。
    :param chunker_version: 切块策略版本。
    :param embedding_model: 生成向量索引时使用的模型标识。
    :param index_status: fresh、stale 或 failed。
    """

    relative_path: str
    sha256: str
    indexed_at: str
    chunker_version: str
    embedding_model: str
    index_status: str


def scan_markdown_files(
    knowledge_root: Path | str,
    exclude_patterns: Sequence[str] | None = None,
) -> list[Path]:
    """扫描可索引 Markdown 文件。

    :param knowledge_root: Markdown 知识库根目录。
    :param exclude_patterns: 需要排除的 glob 模式，未传入时使用默认安全排除规则。
    :return: 按相对路径排序后的 Markdown 文件绝对路径列表。
    """

    root = Path(knowledge_root).resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"Knowledge root does not exist or is not a directory: {root}")

    patterns = tuple(exclude_patterns or DEFAULT_EXCLUDE_PATTERNS)
    files: list[Path] = []
    for path in root.rglob("*.md"):
        if not path.is_file():
            continue
        relative_path = path.relative_to(root).as_posix()
        if _is_excluded(relative_path, patterns):
            continue
        files.append(path)
    return sorted(files, key=lambda item: item.relative_to(root).as_posix())


def build_manifest_records(
    markdown_files: Iterable[Path | str],
    knowledge_root: Path | str,
    *,
    chunker_version: str,
    embedding_model: str,
    indexed_at: str | None = None,
) -> list[ManifestRecord]:
    """根据 Markdown 文件生成 fresh manifest 记录。

    :param markdown_files: 已通过安全排除规则筛选的 Markdown 文件。
    :param knowledge_root: 知识库根目录，用于计算相对路径。
    :param chunker_version: 当前切块策略版本。
    :param embedding_model: 当前 embedding 模型标识。
    :param indexed_at: 可选固定索引时间，便于测试复现。
    :return: manifest 记录列表。
    """

    root = Path(knowledge_root).resolve()
    timestamp = indexed_at or datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
    records: list[ManifestRecord] = []
    for markdown_file in markdown_files:
        path = Path(markdown_file).resolve()
        _ensure_inside_root(path, root)
        records.append(
            ManifestRecord(
                relative_path=path.relative_to(root).as_posix(),
                sha256=sha256_file(path),
                indexed_at=timestamp,
                chunker_version=chunker_version,
                embedding_model=embedding_model,
                index_status="fresh",
            )
        )
    return records


def detect_stale_records(records: Iterable[ManifestRecord], knowledge_root: Path | str) -> list[ManifestRecord]:
    """检查 manifest 记录对应文件是否已经变化。

    :param records: 已有 manifest 记录。
    :param knowledge_root: 知识库根目录。
    :return: 带最新 index_status 的记录列表。
    """

    root = Path(knowledge_root).resolve()
    checked: list[ManifestRecord] = []
    for record in records:
        path = (root / record.relative_path).resolve()
        _ensure_inside_root(path, root)
        if not path.is_file():
            checked.append(replace(record, index_status="failed"))
            continue
        status = "fresh" if sha256_file(path) == record.sha256 else "stale"
        checked.append(replace(record, index_status=status))
    return checked


def manifest_payload(records: Iterable[ManifestRecord], *, generated_at: str | None = None) -> dict[str, object]:
    """构造 manifest JSON payload。

    :param records: manifest 记录。
    :param generated_at: 可选固定生成时间，便于测试复现。
    :return: 可序列化的 manifest payload。
    """

    record_list = list(records)
    timestamp = generated_at or datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
    return {
        "schema_version": MANIFEST_SCHEMA_VERSION,
        "generated_at": timestamp,
        "record_count": len(record_list),
        "records": [asdict(record) for record in record_list],
    }


def save_manifest_records(
    records: Iterable[ManifestRecord],
    manifest_path: Path | str,
    *,
    generated_at: str | None = None,
) -> None:
    """把 manifest 记录写入 JSON 文件。

    :param records: manifest 记录。
    :param manifest_path: JSON 文件输出路径。
    :param generated_at: 可选固定生成时间，便于测试复现。
    :return: None。
    """

    path = Path(manifest_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = manifest_payload(records, generated_at=generated_at)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def load_manifest_records(manifest_path: Path | str) -> list[ManifestRecord]:
    """从 JSON 文件读取 manifest 记录。

    :param manifest_path: JSON manifest 路径。
    :return: manifest 记录列表。
    """

    payload = json.loads(Path(manifest_path).read_text(encoding="utf-8"))
    if payload.get("schema_version") != MANIFEST_SCHEMA_VERSION:
        raise ValueError(f"Unsupported manifest schema version: {payload.get('schema_version')}")
    return [ManifestRecord(**record) for record in payload.get("records", [])]


def sha256_file(path: Path | str) -> str:
    """计算文件 SHA-256。

    :param path: 文件路径。
    :return: 十六进制 SHA-256 字符串。
    """

    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _is_excluded(relative_path: str, patterns: Sequence[str]) -> bool:
    normalized = relative_path.replace("\\", "/")
    lowered = normalized.lower()
    for raw_pattern in patterns:
        pattern = raw_pattern.replace("\\", "/").lower()
        # fnmatch 覆盖普通 glob；额外处理 **/foo 让根目录下的 foo 也能被匹配。
        if fnmatch.fnmatchcase(lowered, pattern):
            return True
        if pattern.startswith("**/") and fnmatch.fnmatchcase(lowered, pattern[3:]):
            return True
        if pattern.endswith("/**"):
            prefix = pattern[:-3]
            if lowered == prefix or lowered.startswith(f"{prefix}/"):
                return True
            if prefix.startswith("**/"):
                root_prefix = prefix[3:]
                if lowered == root_prefix or lowered.startswith(f"{root_prefix}/"):
                    return True
    return False


def _ensure_inside_root(path: Path, root: Path) -> None:
    try:
        path.relative_to(root)
    except ValueError as exc:
        raise ValueError(f"Path is outside knowledge root: {path}") from exc
