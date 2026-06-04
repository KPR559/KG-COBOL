"""Milvus vector database — entity embeddings."""

from __future__ import annotations

import logging
from typing import Any

import numpy as np

from app.config import get_settings

logger = logging.getLogger(__name__)


class MilvusVectorStore:
    def __init__(self) -> None:
        self._client = None
        self._collection = None
        self._connected = False
        self._dim = 384

    def connect(self) -> bool:
        settings = get_settings()
        if not settings.use_milvus:
            return False
        try:
            from pymilvus import Collection, CollectionSchema, DataType, FieldSchema, connections, utility

            connections.connect(
                alias="default",
                host=settings.milvus_host,
                port=str(settings.milvus_port),
            )
            self._client = connections
            name = settings.milvus_collection
            if utility.has_collection(name):
                self._collection = Collection(name)
            else:
                fields = [
                    FieldSchema(name="entity_id", dtype=DataType.VARCHAR, max_length=256, is_primary=True),
                    FieldSchema(name="label", dtype=DataType.VARCHAR, max_length=256),
                    FieldSchema(name="entity_type", dtype=DataType.VARCHAR, max_length=64),
                    FieldSchema(name="embedding", dtype=DataType.FLOAT_VECTOR, dim=self._dim),
                ]
                schema = CollectionSchema(fields, description="COBOL entity embeddings")
                self._collection = Collection(name, schema)
                self._collection.create_index(
                    "embedding",
                    {"index_type": "IVF_FLAT", "metric_type": "COSINE", "params": {"nlist": 128}},
                )
            self._collection.load()
            self._connected = True
            return True
        except Exception as e:
            logger.warning("Milvus unavailable: %s", e)
            self._connected = False
            return False

    @property
    def connected(self) -> bool:
        if not self._connected:
            return self.connect()
        return self._connected

    def clear(self) -> None:
        if not self._connected or self._collection is None:
            return
        try:
            self._collection.delete(expr='entity_id != ""')
            self._collection.flush()
        except Exception as e:
            logger.warning("Milvus clear failed: %s", e)

    def upsert_batch(
        self,
        entity_ids: list[str],
        labels: list[str],
        types: list[str],
        embeddings: list[np.ndarray],
    ) -> int:
        if not self._connected or self._collection is None:
            return 0
        vectors = [e.tolist() for e in embeddings]
        data = [entity_ids, labels, types, vectors]
        self._collection.upsert(data)
        self._collection.flush()
        return len(entity_ids)

    def search(self, query_vector: np.ndarray, top_k: int = 5) -> list[dict[str, Any]]:
        if not self._connected or self._collection is None:
            return []
        results = self._collection.search(
            data=[query_vector.tolist()],
            anns_field="embedding",
            param={"metric_type": "COSINE", "params": {"nprobe": 16}},
            limit=top_k,
            output_fields=["label", "entity_type"],
        )
        hits = []
        for hit in results[0]:
            hits.append(
                {
                    "entity_id": hit.id,
                    "label": hit.entity.get("label"),
                    "entity_type": hit.entity.get("entity_type"),
                    "similarity": float(hit.distance),
                }
            )
        return hits


_store: MilvusVectorStore | None = None


def get_milvus() -> MilvusVectorStore:
    global _store
    if _store is None:
        _store = MilvusVectorStore()
        _store.connect()
    return _store
