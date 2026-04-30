"""当前文件作用：验证 DashScope embedding 接入和向量索引降级行为。"""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ai_local_knowledge_base.storage.vector_index import rebuild_vector_index, search_vector_index


class DashScopeEmbeddingTests(unittest.TestCase):
    def test_rebuild_vector_index_uses_dashscope_dense_vectors_when_env_key_exists(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            index_path = Path(temp_dir) / "index" / "vectors.json"
            (root / "cards").mkdir(parents=True)
            (root / "cards" / "agent-rag.md").write_text(
                "# Agent RAG\nAgentic retrieval combines planning and grounded knowledge.\n",
                encoding="utf-8",
            )
            captured_requests: list[dict[str, object]] = []

            def fake_post_json(url: str, headers: dict[str, str], payload: dict[str, object], timeout: int) -> dict[str, object]:
                captured_requests.append({"url": url, "headers": headers, "payload": payload, "timeout": timeout})
                return {"data": [{"index": 0, "embedding": [0.1, 0.2, 0.3]}]}

            with patch.dict(os.environ, {"DASHSCOPE_API_KEY": "fake-key"}, clear=False):
                with patch("ai_local_knowledge_base.storage.embeddings._post_json", fake_post_json):
                    stats = rebuild_vector_index(
                        root,
                        index_path,
                        embedding_provider="dashscope",
                        embedding_model="text-embedding-v4",
                        embedding_dimension=1024,
                        embedding_api_base="https://dashscope.aliyuncs.com/compatible-mode/v1",
                        embedding_api_key_env="DASHSCOPE_API_KEY",
                        embedding_batch_size=10,
                    )

            payload = json.loads(index_path.read_text(encoding="utf-8"))
            self.assertEqual(stats["embedding_provider"], "dashscope")
            self.assertEqual(payload["embedding_provider"], "dashscope")
            self.assertEqual(payload["embedding_model"], "text-embedding-v4")
            self.assertEqual(payload["embedding_dimension"], 1024)
            self.assertEqual(payload["vector_type"], "dense")
            self.assertEqual(payload["documents"][0]["vector"], [0.1, 0.2, 0.3])
            self.assertEqual(captured_requests[0]["url"], "https://dashscope.aliyuncs.com/compatible-mode/v1/embeddings")
            self.assertEqual(captured_requests[0]["headers"]["Authorization"], "Bearer fake-key")
            self.assertEqual(captured_requests[0]["payload"]["model"], "text-embedding-v4")
            self.assertEqual(captured_requests[0]["payload"]["dimensions"], 1024)
            self.assertEqual(captured_requests[0]["payload"]["encoding_format"], "float")

    def test_rebuild_vector_index_truncates_long_dashscope_inputs(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            index_path = Path(temp_dir) / "index" / "vectors.json"
            (root / "cards").mkdir(parents=True)
            (root / "cards" / "long.md").write_text(
                "# Long Doc\n" + ("Agent RAG " * 1200),
                encoding="utf-8",
            )
            captured_lengths: list[int] = []

            def fake_post_json(url: str, headers: dict[str, str], payload: dict[str, object], timeout: int) -> dict[str, object]:
                inputs = payload["input"]
                assert isinstance(inputs, list)
                captured_lengths.extend(len(str(item)) for item in inputs)
                if any(length > 8192 for length in captured_lengths):
                    raise AssertionError("DashScope input should be capped before request")
                return {"data": [{"index": index, "embedding": [0.1, 0.2, 0.3]} for index, _ in enumerate(inputs)]}

            with patch.dict(os.environ, {"DASHSCOPE_API_KEY": "fake-key"}, clear=False):
                with patch("ai_local_knowledge_base.storage.embeddings._post_json", fake_post_json):
                    stats = rebuild_vector_index(
                        root,
                        index_path,
                        embedding_provider="dashscope",
                        embedding_model="text-embedding-v4",
                        embedding_dimension=1024,
                        embedding_api_base="https://dashscope.aliyuncs.com/compatible-mode/v1",
                        embedding_api_key_env="DASHSCOPE_API_KEY",
                        embedding_batch_size=10,
                    )

            self.assertEqual(stats["embedding_provider"], "dashscope")
            self.assertEqual(captured_lengths, [8192])

    def test_rebuild_vector_index_falls_back_to_local_when_dashscope_key_is_missing(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            index_path = Path(temp_dir) / "index" / "vectors.json"
            (root / "cards").mkdir(parents=True)
            (root / "cards" / "agent-rag.md").write_text(
                "# Agent RAG\nAgentic retrieval combines planning and grounded knowledge.\n",
                encoding="utf-8",
            )

            with patch.dict(os.environ, {}, clear=True):
                stats = rebuild_vector_index(
                    root,
                    index_path,
                    embedding_provider="dashscope",
                    embedding_model="text-embedding-v4",
                    embedding_api_key_env="DASHSCOPE_API_KEY",
                    embedding_fallback_provider="local-token-v1",
                )

            payload = json.loads(index_path.read_text(encoding="utf-8"))
            self.assertEqual(stats["embedding_provider"], "local-token-v1")
            self.assertEqual(payload["embedding_provider"], "local-token-v1")
            self.assertEqual(payload["requested_embedding_provider"], "dashscope")
            self.assertEqual(payload["vector_type"], "term-frequency")

    def test_rebuild_vector_index_rejects_unknown_embedding_provider(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "AI-KB"
            index_path = Path(temp_dir) / "index" / "vectors.json"
            (root / "cards").mkdir(parents=True)
            (root / "cards" / "agent-rag.md").write_text("# Agent RAG\n", encoding="utf-8")

            with self.assertRaises(ValueError):
                rebuild_vector_index(
                    root,
                    index_path,
                    embedding_provider="dashcope",
                    embedding_model="text-embedding-v4",
                )

    def test_search_vector_index_uses_dashscope_query_vector_for_dense_index(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            index_path = Path(temp_dir) / "vectors.json"
            index_path.write_text(
                json.dumps(
                    {
                        "schema_version": "ai-local-kb-vector-v1",
                        "embedding_provider": "dashscope",
                        "requested_embedding_provider": "dashscope",
                        "embedding_model": "text-embedding-v4",
                        "embedding_dimension": 3,
                        "embedding_api_base": "https://dashscope.aliyuncs.com/compatible-mode/v1",
                        "embedding_api_key_env": "DASHSCOPE_API_KEY",
                        "vector_type": "dense",
                        "document_count": 2,
                        "documents": [
                            {
                                "relative_path": "cards/agent-rag.md",
                                "title": "Agent RAG",
                                "vector": [1.0, 0.0, 0.0],
                            },
                            {
                                "relative_path": "cards/docker.md",
                                "title": "Docker",
                                "vector": [0.0, 1.0, 0.0],
                            },
                        ],
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )

            def fake_post_json(url: str, headers: dict[str, str], payload: dict[str, object], timeout: int) -> dict[str, object]:
                return {"data": [{"index": 0, "embedding": [0.9, 0.1, 0.0]}]}

            with patch.dict(os.environ, {"DASHSCOPE_API_KEY": "fake-key"}, clear=False):
                with patch("ai_local_knowledge_base.storage.embeddings._post_json", fake_post_json):
                    results = search_vector_index(index_path, "agent retrieval", top_k=2)

            self.assertEqual(results[0].relative_path, "cards/agent-rag.md")
            self.assertGreater(results[0].score, results[1].score)


if __name__ == "__main__":
    unittest.main()
