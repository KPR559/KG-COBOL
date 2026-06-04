"""Hugging Face Transformers + PyTorch embeddings with offline fallback."""

from __future__ import annotations

import hashlib
import logging
import os
from pathlib import Path

import numpy as np

from app.config import get_settings

import truststore

truststore.inject_into_ssl()

logger = logging.getLogger(__name__)

_DEFAULT_HF_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
_EMBED_DIM = 384

_st_model = None
_embed_mode: str = "uninitialized"  # hf | fallback-hash


def embed_mode() -> str:
    return _embed_mode


def _resolve_model_id() -> str:
    settings = get_settings()
    candidate = (settings.hf_model_name or "").strip()
    if not candidate:
        return _DEFAULT_HF_MODEL

    path = Path(candidate)
    if path.is_dir() and (path / "config.json").is_file():
        return str(path)

    if path.is_dir():
        logger.warning("HF model path %s is not a valid snapshot; using %s", path, _DEFAULT_HF_MODEL)
        return _DEFAULT_HF_MODEL

    if "/" not in candidate and "\\" not in candidate:
        return candidate

    if path.exists():
        return str(path)

    logger.warning("HF model path %s not found; using %s", candidate, _DEFAULT_HF_MODEL)
    return _DEFAULT_HF_MODEL


def _cache_has_model(model_id: str) -> bool:
    """True if Hugging Face hub cache already contains this model (e.g. Docker build)."""
    if "/" not in model_id:
        return False
    cache = Path(os.environ.get("HF_HOME", Path.home() / ".cache/huggingface"))
    hub = cache / "hub"
    if not hub.is_dir():
        return False
    org, name = model_id.split("/", 1)
    # hub/models--org--name/snapshots/*
    pattern = f"models--{org}--{name.replace('/', '--')}"
    return any(hub.glob(f"{pattern}/snapshots/*"))


def _load_sentence_transformer():
    global _st_model, _embed_mode

    if _st_model is not None:
        return _st_model

    from sentence_transformers import SentenceTransformer

    model_id = _resolve_model_id()
    local_only = Path(model_id).is_dir() or _cache_has_model(model_id)

    logger.info("Loading SentenceTransformer: %s (local_only=%s)", model_id, local_only)
    _st_model = SentenceTransformer(model_id, local_files_only=local_only)
    _embed_mode = "hf"
    return _st_model


def _fallback_vector(text: str) -> np.ndarray:
    """Deterministic 384-dim vector when HF hub is unreachable (e.g. corporate SSL)."""
    seed = hashlib.sha256(text.encode("utf-8")).digest()
    rng = np.random.default_rng(int.from_bytes(seed[:8], "big"))
    vec = rng.standard_normal(_EMBED_DIM).astype(np.float32)
    norm = np.linalg.norm(vec)
    return vec / (norm or 1.0)


def _ensure_embedder() -> None:
    global _embed_mode
    if _embed_mode != "uninitialized":
        return
    try:
        _load_sentence_transformer()
    except Exception as e:
        logger.warning("HF embeddings unavailable (%s); using hash fallback", e)
        _embed_mode = "fallback-hash"


def embed_text(text: str) -> np.ndarray:
    _ensure_embedder()
    if _embed_mode == "hf" and _st_model is not None:
        vec = _st_model.encode(text, convert_to_numpy=True, show_progress_bar=False)
        return vec.astype(np.float32)
    return _fallback_vector(text)


def embed_batch(texts: list[str]) -> list[np.ndarray]:
    _ensure_embedder()
    if _embed_mode == "hf" and _st_model is not None:
        vecs = _st_model.encode(texts, convert_to_numpy=True, show_progress_bar=False)
        return [v.astype(np.float32) for v in vecs]
    return [_fallback_vector(t) for t in texts]
