"""Entity embeddings — Hugging Face vectors indexed in Milvus + in-memory fallback."""

from __future__ import annotations

import logging
from typing import Any

import numpy as np

from app.config import get_settings
from app.infrastructure.milvus_store import get_milvus
from app.ml.huggingface_embeddings import embed_text

logger = logging.getLogger(__name__)
_fallback_vectors: dict[str, np.ndarray] = {}
_fallback_labels: dict[str, str] = {}
_fallback_meta: dict[str, dict[str, Any]] = {}


def clear_embeddings() -> None:
    _fallback_vectors.clear()
    _fallback_labels.clear()
    _fallback_meta.clear()
    milvus = get_milvus()
    if milvus.connected:
        milvus.clear()


def build_entity_text(
    label: str,
    etype: str,
    *,
    source_file: str = "",
    properties: dict | None = None,
    code_snippet: str = "",
) -> str:
    """Rich text for sentence-transformer encoding (type-aware templates)."""
    props = properties or {}
    label = (label or "").strip()
    etype = (etype or "entity").lower()

    if etype == "program":
        return (
            f"COBOL program {label}. PROGRAM-ID procedure division business logic. "
            f"Source: {source_file or 'workspace'}."
        )
    if etype == "variable":
        pic = props.get("pic", "")
        return (
            f"COBOL data item field {label}. Working storage linkage section variable. "
            f"{f'PICTURE {pic}. ' if pic else ''}Source file {source_file or 'workspace'}."
        )
    if etype == "copybook":
        return f"COBOL copybook {label}. Shared data definitions COPY statement. {source_file}."
    if etype == "file":
        return f"COBOL file {label}. FILE-SECTION READ WRITE sequential indexed organization."
    if etype == "table":
        return f"COBOL table or report {label}. Data store WRITE target."
    if etype == "section":
        return f"COBOL procedure section {label}. PERFORM paragraph entry point."
    if etype == "rule":
        return f"COBOL business rule. {code_snippet or label}. Conditional logic MOVE COMPUTE CALL."
    return f"COBOL entity {etype} {label}. {source_file}."


def build_meaning_text(label: str, category: str) -> str:
    return f"Semantic meaning category {category}: {label}. COBOL identifier interpretation."


def cosine_similarity(a: np.ndarray, b: np.ndarray) -> float:
    a = np.asarray(a, dtype=np.float32).flatten()
    b = np.asarray(b, dtype=np.float32).flatten()
    denom = float(np.linalg.norm(a) * np.linalg.norm(b))
    if denom < 1e-9:
        return 0.0
    return float(np.dot(a, b) / denom)


def cosine_to_unit(score: float) -> float:
    """Map cosine [-1, 1] to confidence signal [0, 1]."""
    return float(np.clip((score + 1.0) / 2.0, 0.0, 1.0))


def get_vector(entity_id: str) -> np.ndarray | None:
    return _fallback_vectors.get(entity_id)


def get_vector_for_label(kg, label: str) -> np.ndarray | None:
    for nid in kg.find_by_name(label):
        vec = get_vector(nid)
        if vec is not None:
            return vec
    return None


def embed_entity(
    label: str,
    etype: str,
    *,
    source_file: str = "",
    properties: dict | None = None,
    code_snippet: str = "",
) -> np.ndarray:
    text = build_entity_text(
        label, etype, source_file=source_file, properties=properties, code_snippet=code_snippet
    )
    return embed_text(text)


def embed_meaning(label: str, category: str) -> np.ndarray:
    return embed_text(build_meaning_text(label, category))


def index_from_graph(kg) -> int:
    entity_ids: list[str] = []
    labels: list[str] = []
    types: list[str] = []
    vectors: list[np.ndarray] = []

    for nid, data in kg.graph.nodes(data=True):
        label = data.get("label", nid)
        etype = data.get("type", "entity")
        source_file = data.get("source_file", "")
        props = {k: v for k, v in data.items() if k not in ("label", "type", "source_file")}
        text = build_entity_text(label, etype, source_file=source_file, properties=props)
        vec = embed_text(text)
        entity_ids.append(nid)
        labels.append(label)
        types.append(etype)
        vectors.append(vec)
        _fallback_vectors[nid] = vec
        _fallback_labels[nid] = label
        _fallback_meta[nid] = {"label": label, "type": etype, "text": text}

    milvus = get_milvus()
    if milvus.connected and entity_ids:
        milvus.upsert_batch(entity_ids, labels, types, vectors)
    return len(entity_ids)


def similar_entities(query: str, top_k: int = 5) -> list[dict]:
    qvec = embed_text(query)
    milvus = get_milvus()
    if milvus.connected:
        hits = milvus.search(qvec, top_k)
        if hits:
            return [
                {
                    "entity_id": h["entity_id"],
                    "label": h.get("label"),
                    "similarity": round(1 - h.get("similarity", 0), 4),
                }
                for h in hits
            ]

    if not _fallback_vectors:
        return []
    scores = []
    for eid, vec in _fallback_vectors.items():
        sim = cosine_similarity(qvec, vec)
        scores.append((eid, sim))
    scores.sort(key=lambda x: x[1], reverse=True)
    return [
        {
            "entity_id": eid,
            "label": _fallback_labels.get(eid, eid),
            "similarity": round(sim, 4),
        }
        for eid, sim in scores[:top_k]
    ]
