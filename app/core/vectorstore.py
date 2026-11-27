from __future__ import annotations

import json
import math
import threading
from abc import ABC, abstractmethod
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.config import settings
from app.utils import logger


class BaseVectorStore(ABC):
    backend: str = "base"

    @abstractmethod
    def add(
        self,
        ids: list[str],
        documents: list[str],
        metadatas: list[dict[str, Any]],
        embeddings: list[list[float]],
    ) -> None: ...

    @abstractmethod
    def query(
        self,
        embedding: list[float],
        top_k: int,
        where: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]: ...

    @abstractmethod
    def delete_by_doc(self, doc_id: str) -> None: ...

    @abstractmethod
    def count(self) -> int: ...

    @abstractmethod
    def clear(self) -> None: ...


class ChromaVectorStore(BaseVectorStore):
    backend = "chroma"

    def __init__(self) -> None:
        import chromadb

        settings.chroma_dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._client = chromadb.PersistentClient(path=str(settings.chroma_dir))
        self._collection = self._client.get_or_create_collection(
            name=settings.collection_name,
            metadata={"hnsw:space": "cosine"},
        )

    def add(self, ids, documents, metadatas, embeddings) -> None:
        if not ids:
            return
        with self._lock:
            self._collection.upsert(
                ids=ids,
                documents=documents,
                metadatas=metadatas,
                embeddings=embeddings,
            )

    def query(self, embedding, top_k, where=None):
        if self._collection.count() == 0:
            return []
        result = self._collection.query(
            query_embeddings=[embedding],
            n_results=max(1, top_k),
            where=where or None,
            include=["documents", "metadatas", "distances"],
        )
        items: list[dict[str, Any]] = []
        ids = (result.get("ids") or [[]])[0]
        documents = (result.get("documents") or [[]])[0]
        metadatas = (result.get("metadatas") or [[]])[0]
        distances = (result.get("distances") or [[]])[0]
        for idx, item_id in enumerate(ids):
            distance = distances[idx] if idx < len(distances) else 1.0
            items.append(
                {
                    "id": item_id,
                    "document": documents[idx] if idx < len(documents) else "",
                    "metadata": metadatas[idx] if idx < len(metadatas) else {},
                    "score": max(0.0, min(1.0, 1.0 - float(distance))),
                }
            )
        return items

    def delete_by_doc(self, doc_id: str) -> None:
        with self._lock:
            self._collection.delete(where={"doc_id": doc_id})

    def count(self) -> int:
        return int(self._collection.count())

    def clear(self) -> None:
        with self._lock:
            try:
                self._client.delete_collection(settings.collection_name)
            except Exception:  # noqa: BLE001
                pass
            self._collection = self._client.get_or_create_collection(
                name=settings.collection_name,
                metadata={"hnsw:space": "cosine"},
            )


class LocalVectorStore(BaseVectorStore):
    """Chroma 不可用时的兼容实现，接口一致，余弦相似度检索。"""

    backend = "local-json"

    def __init__(self, path: Path | None = None) -> None:
        self.path = path or settings.local_vectors_path
        self._lock = threading.Lock()
        self._items: list[dict[str, Any]] | None = None

    def _load(self) -> list[dict[str, Any]]:
        if self._items is None:
            if self.path.exists():
                try:
                    self._items = json.loads(self.path.read_text(encoding="utf-8"))
                except Exception as exc:  # noqa: BLE001
                    logger.warning("本地向量文件损坏，重建: %s", exc)
                    self._items = []
            else:
                self._items = []
        return self._items

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp = self.path.with_suffix(".tmp")
        temp.write_text(json.dumps(self._items or [], ensure_ascii=False), encoding="utf-8")
        temp.replace(self.path)

    def add(self, ids, documents, metadatas, embeddings) -> None:
        if not ids:
            return
        with self._lock:
            items = self._load()
            incoming = set(ids)
            items[:] = [item for item in items if item["id"] not in incoming]
            for idx, item_id in enumerate(ids):
                items.append(
                    {
                        "id": item_id,
                        "document": documents[idx],
                        "metadata": metadatas[idx],
                        "embedding": embeddings[idx],
                    }
                )
            self._save()

    def query(self, embedding, top_k, where=None):
        with self._lock:
            items = list(self._load())
        scored: list[dict[str, Any]] = []
        for item in items:
            metadata = item.get("metadata") or {}
            if where and any(metadata.get(key) != value for key, value in where.items()):
                continue
            vector = item.get("embedding") or []
            dot = sum(a * b for a, b in zip(embedding, vector))
            norm_a = math.sqrt(sum(a * a for a in embedding)) or 1.0
            norm_b = math.sqrt(sum(b * b for b in vector)) or 1.0
            scored.append(
                {
                    "id": item["id"],
                    "document": item.get("document", ""),
                    "metadata": metadata,
                    "score": max(0.0, min(1.0, dot / (norm_a * norm_b))),
                }
            )
        scored.sort(key=lambda x: x["score"], reverse=True)
        return scored[:top_k]

    def delete_by_doc(self, doc_id: str) -> None:
        with self._lock:
            items = self._load()
            items[:] = [item for item in items if (item.get("metadata") or {}).get("doc_id") != doc_id]
            self._save()

    def count(self) -> int:
        with self._lock:
            return len(self._load())

    def clear(self) -> None:
        with self._lock:
            self._items = []
            self._save()


@lru_cache
def get_vectorstore() -> BaseVectorStore:
    if settings.vector_store.lower() != "local":
        try:
            store = ChromaVectorStore()
            logger.info("向量库后端: Chroma (%s)", settings.chroma_dir)
            return store
        except Exception as exc:  # noqa: BLE001
            logger.warning("Chroma 初始化失败，回退本地向量库: %s", exc)
    store = LocalVectorStore()
    logger.info("向量库后端: 本地 JSON (%s)", settings.local_vectors_path)
    return store
