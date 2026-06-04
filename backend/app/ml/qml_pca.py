"""PCA projection: full embedding (e.g. 384-d) → compact QML feature vector (default 8-d)."""

from __future__ import annotations

import logging
from pathlib import Path

import numpy as np

from app.config import get_settings

logger = logging.getLogger(__name__)

PARAM_VERSION = 1
_cached: tuple[np.ndarray, np.ndarray] | None = None


def pca_path() -> Path:
    settings = get_settings()
    if settings.qml_pca_path:
        return Path(settings.qml_pca_path)
    return Path(__file__).resolve().parents[2] / "data" / "qml_pca.npz"


def fit_pca(vectors: np.ndarray, n_components: int) -> tuple[np.ndarray, np.ndarray]:
    """Fit PCA via SVD (no sklearn dependency). Returns (mean, components)."""
    x = np.asarray(vectors, dtype=float)
    if x.ndim != 2 or x.shape[0] < 2:
        raise ValueError("Need at least two embedding rows to fit PCA")

    n_components = min(n_components, x.shape[1], x.shape[0])
    mean = x.mean(axis=0)
    xc = x - mean
    _, _, vt = np.linalg.svd(xc, full_matrices=False)
    components = vt[:n_components]
    return mean, components


def save_pca(mean: np.ndarray, components: np.ndarray) -> Path:
    path = pca_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    np.savez(
        path,
        mean=np.asarray(mean, dtype=float),
        components=np.asarray(components, dtype=float),
        version=np.array([PARAM_VERSION], dtype=int),
    )
    global _cached
    _cached = (mean, components)
    return path


def load_pca() -> tuple[np.ndarray, np.ndarray] | None:
    global _cached
    if _cached is not None:
        return _cached

    path = pca_path()
    if not path.is_file():
        return None

    data = np.load(path)
    mean = np.asarray(data["mean"], dtype=float)
    components = np.asarray(data["components"], dtype=float)
    _cached = (mean, components)
    return _cached


def clear_pca_cache() -> None:
    global _cached
    _cached = None


def transform_embedding(vec: np.ndarray) -> np.ndarray:
    """Project one embedding to PCA space (length = qml_pca_components, default 8)."""
    model = load_pca()
    if model is None:
        settings = get_settings()
        n = settings.qml_pca_components
        vec = np.asarray(vec, dtype=float).ravel()
        if len(vec) <= n:
            out = np.zeros(n, dtype=float)
            out[: len(vec)] = vec
            return out
        return vec[:n]

    mean, components = model
    return (np.asarray(vec, dtype=float).ravel() - mean) @ components.T


def amplitude_ready(features: np.ndarray) -> np.ndarray:
    """Map PCA features to a normalized positive vector for AmplitudeEmbedding (length 2^n)."""
    settings = get_settings()
    n_qubits = int(np.ceil(np.log2(settings.qml_pca_components)))
    dim = 2**n_qubits
    f = np.asarray(features, dtype=float).ravel()
    padded = np.zeros(dim, dtype=float)
    padded[: min(len(f), dim)] = f[:dim]
    shifted = padded - float(padded.min()) + 1e-8
    return shifted / (shifted.sum() or 1.0)


def collect_corpus_embedding_matrix() -> np.ndarray:
    """Gather entity + meaning prototype vectors from workspace for PCA fitting."""
    rows: list[np.ndarray] = []

    try:
        from app.graph.graph_store import get_graph_store
        from app.semantic.corpus_vocabulary import get_corpus
        from app.semantic.embeddings import embed_entity, embed_meaning, get_vector_for_label
        from app.semantic.token_analyzer import infer_meanings_from_name

        kg = get_graph_store()
        seen: set[str] = set()

        for field in get_corpus().identifiers:
            name = field.upper()
            if name in seen:
                continue
            seen.add(name)

            entity_vec = get_vector_for_label(kg, name)
            if entity_vec is None:
                etype = "variable"
                for nid in kg.find_by_name(name):
                    etype = kg.graph.nodes.get(nid, {}).get("type", etype)
                    break
                entity_vec = embed_entity(name, etype)
            rows.append(np.asarray(entity_vec, dtype=float).ravel())

            for c in infer_meanings_from_name(name):
                rows.append(np.asarray(embed_meaning(c.label, c.category), dtype=float).ravel())
    except Exception as e:
        logger.warning("Corpus vectors for PCA skipped (%s)", e)

    if len(rows) < 2:
        from app.semantic.embeddings import embed_entity

        probe = embed_entity("PROBE-FIELD", "variable")
        dim = len(np.asarray(probe, dtype=float).ravel())
        rng = np.random.default_rng(0)
        rows = [rng.standard_normal(dim).astype(float) for _ in range(32)]

    lengths = [len(r) for r in rows]
    target_dim = max(set(lengths), key=lengths.count)
    uniform = [r for r in rows if len(r) == target_dim]
    return np.vstack(uniform if len(uniform) >= 2 else rows)


def ensure_pca_fitted(*, force: bool = False) -> tuple[np.ndarray, np.ndarray]:
    if not force and load_pca() is not None:
        return load_pca()  # type: ignore[return-value]

    settings = get_settings()
    matrix = collect_corpus_embedding_matrix()
    mean, components = fit_pca(matrix, settings.qml_pca_components)
    save_pca(mean, components)
    logger.info(
        "QML PCA fitted (%d vectors → %d components) → %s",
        matrix.shape[0],
        components.shape[0],
        pca_path(),
    )
    return mean, components
