from __future__ import annotations

import hashlib
import math
from collections import Counter
from functools import lru_cache

import httpx

from app.config import settings
from app.utils import logger, tokenize


class LocalHashingEmbedder:
    """确定性中文哈希向量。

    不依赖任何外部服务或模型文件，保证项目开箱即可检索；
    中文单字 + 二元组哈希到固定维度并做 L2 归一化，配合关键词混合重排可覆盖演示场景。
    """

    name = "local-hash"

    def __init__(self, dim: int | None = None):
        self.dim = dim or settings.embedding_dim

    def _embed_one(self, text: str) -> list[float]:
        counts = Counter(tokenize(text))
        vector = [0.0] * self.dim
        for token, tf in counts.items():
            digest = hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest()
            value = int.from_bytes(digest, "little")
            index = value % self.dim
            sign = 1.0 if (value >> 63) & 1 else -1.0
            weight = (1.0 + math.log(tf)) * (1.15 if len(token) > 1 else 0.85)
            vector[index] += sign * weight
        norm = math.sqrt(sum(v * v for v in vector))
        if norm > 0:
            vector = [v / norm for v in vector]
        return vector

    def embed_query(self, text: str) -> list[float]:
        return self._embed_one(text)

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._embed_one(text) for text in texts]


class OpenAIEmbedder:
    """OpenAI 兼容的 embeddings 接口，失败时自动回退到离线向量。"""

    name = "openai-embedding"

    def __init__(self) -> None:
        profile = settings.embedding_profile()
        self.base_url = profile["base_url"]
        self.api_key = profile["api_key"]
        self.model = profile["model"]
        self.fallback = LocalHashingEmbedder()

    def _request(self, texts: list[str]) -> list[list[float]]:
        if not self.base_url or not self.api_key:
            raise RuntimeError("未配置 embedding 服务")
        headers = {"Authorization": f"Bearer {self.api_key}"}
        vectors: list[list[float]] = []
        with httpx.Client(timeout=settings.llm_timeout) as client:
            for start in range(0, len(texts), 32):
                batch = texts[start : start + 32]
                response = client.post(
                    f"{self.base_url}/embeddings",
                    headers=headers,
                    json={"model": self.model, "input": batch},
                )
                response.raise_for_status()
                data = response.json()["data"]
                vectors.extend(item["embedding"] for item in sorted(data, key=lambda x: x["index"]))
        return vectors

    def embed_query(self, text: str) -> list[float]:
        try:
            return self._request([text])[0]
        except Exception as exc:  # noqa: BLE001
            logger.warning("embedding 服务不可用，回退离线向量: %s", exc)
            return self.fallback.embed_query(text)

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        try:
            return self._request(texts)
        except Exception as exc:  # noqa: BLE001
            logger.warning("embedding 服务不可用，回退离线向量: %s", exc)
            return self.fallback.embed_documents(texts)


@lru_cache
def get_embedder() -> LocalHashingEmbedder | OpenAIEmbedder:
    if settings.embedding_provider.lower() == "openai":
        return OpenAIEmbedder()
    return LocalHashingEmbedder()
