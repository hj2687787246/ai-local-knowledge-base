"""当前文件作用：封装本地词项向量和 DashScope embedding 调用。"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Sequence


DASHSCOPE_OPENAI_COMPATIBLE_BASE = "https://dashscope.aliyuncs.com/compatible-mode/v1"
LOCAL_TOKEN_PROVIDER = "local-token-v1"
DASHSCOPE_MAX_INPUT_CHARS = 8192


class EmbeddingBackendError(RuntimeError):
    """向量模型调用失败。

    :param message: 失败原因。错误信息不能包含 API Key。
    """


@dataclass(frozen=True)
class DashScopeEmbeddingSettings:
    """DashScope embedding 调用配置。

    :param model: DashScope embedding 模型名。
    :param dimension: 输出向量维度；0 表示使用模型默认维度。
    :param api_base: OpenAI compatible API base，不包含 `/embeddings`。
    :param api_key_env: 存放 API Key 的环境变量名。
    :param batch_size: 单次请求文本数量。
    :param timeout_seconds: HTTP 超时秒数。
    """

    model: str
    dimension: int = 0
    api_base: str = DASHSCOPE_OPENAI_COMPATIBLE_BASE
    api_key_env: str = "DASHSCOPE_API_KEY"
    batch_size: int = 10
    timeout_seconds: int = 30


def embed_texts_with_dashscope(texts: Sequence[str], settings: DashScopeEmbeddingSettings) -> list[list[float]]:
    """使用 DashScope OpenAI compatible embeddings API 生成 dense vector。

    :param texts: 待向量化文本，顺序必须和返回向量保持一致。
    :param settings: DashScope 调用配置。
    :return: 与输入文本一一对应的 dense vector。
    """

    if not texts:
        return []
    api_key = os.environ.get(settings.api_key_env, "").strip()
    if not api_key:
        raise EmbeddingBackendError(f"Missing API key environment variable: {settings.api_key_env}")

    vectors: list[list[float]] = []
    batch_size = max(settings.batch_size, 1)
    url = f"{settings.api_base.rstrip('/')}/embeddings"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    for start in range(0, len(texts), batch_size):
        batch = [_prepare_dashscope_input(text) for text in texts[start : start + batch_size]]
        payload: dict[str, object] = {
            "model": settings.model,
            "input": batch,
            "encoding_format": "float",
        }
        if settings.dimension > 0:
            payload["dimensions"] = settings.dimension
        response = _post_json(url, headers, payload, settings.timeout_seconds)
        data = response.get("data")
        if not isinstance(data, list):
            raise EmbeddingBackendError("DashScope embedding response missing data list")
        indexed_vectors: list[tuple[int, list[float]]] = []
        for item in data:
            if not isinstance(item, dict):
                raise EmbeddingBackendError("DashScope embedding response item is not an object")
            raw_embedding = item.get("embedding")
            if not isinstance(raw_embedding, list):
                raise EmbeddingBackendError("DashScope embedding response item missing embedding")
            index = int(item.get("index", len(indexed_vectors)))
            indexed_vectors.append((index, [float(value) for value in raw_embedding]))
        vectors.extend(vector for _, vector in sorted(indexed_vectors, key=lambda pair: pair[0]))

    if len(vectors) != len(texts):
        raise EmbeddingBackendError("DashScope embedding response count does not match request count")
    return vectors


def _prepare_dashscope_input(text: str) -> str:
    """清洗 DashScope embedding 输入。

    :param text: 原始待向量化文本。
    :return: 满足 DashScope 单条输入长度约束的文本。
    """

    cleaned = text.strip()
    if not cleaned:
        return " "
    # DashScope 会拒绝超过 8192 的单条输入；截断在请求边界，避免整轮索引降级。
    return cleaned[:DASHSCOPE_MAX_INPUT_CHARS]


def _post_json(url: str, headers: dict[str, str], payload: dict[str, object], timeout: int) -> dict[str, object]:
    """发送 JSON POST 请求。

    :param url: 请求地址。
    :param headers: 请求头。
    :param payload: JSON 请求体。
    :param timeout: HTTP 超时秒数。
    :return: JSON 响应对象。
    """

    request = urllib.request.Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise EmbeddingBackendError(f"DashScope embedding HTTP {exc.code}: {detail[:240]}") from exc
    except urllib.error.URLError as exc:
        raise EmbeddingBackendError(f"DashScope embedding request failed: {exc.reason}") from exc
    try:
        decoded = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise EmbeddingBackendError("DashScope embedding response is not valid JSON") from exc
    if not isinstance(decoded, dict):
        raise EmbeddingBackendError("DashScope embedding response is not a JSON object")
    return decoded
