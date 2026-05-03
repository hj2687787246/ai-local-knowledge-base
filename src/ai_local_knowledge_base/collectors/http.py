"""当前文件作用：提供采集器共享的只读 HTTP 获取能力。"""

from __future__ import annotations

import ssl
from urllib.request import Request, urlopen


def fetch_text(url: str, *, timeout: int = 20) -> str:
    """获取远程文本。

    :param url: 远程 URL。
    :param timeout: 超时时间秒数。
    :return: UTF-8 文本。
    """

    request = Request(url, headers={"User-Agent": "ai-local-knowledge-base/0.1"})
    context = _ssl_context()
    with urlopen(request, timeout=timeout, context=context) as response:
        return response.read().decode("utf-8", errors="replace")


def _ssl_context() -> ssl.SSLContext | None:
    cafile = _certifi_cafile()
    if not cafile:
        return None
    return ssl.create_default_context(cafile=cafile)


def _certifi_cafile() -> str:
    try:
        import certifi

        return certifi.where()
    except ImportError:
        pass

    try:
        from pip._vendor import certifi as pip_certifi

        return pip_certifi.where()
    except ImportError:
        return ""
