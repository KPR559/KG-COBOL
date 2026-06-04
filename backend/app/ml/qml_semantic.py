"""
PennyLane QML semantic classifier.

Pipeline: 384-d (HF) embedding → PCA → 8-d feature vector → AmplitudeEmbedding
          → StronglyEntanglingLayers → meaning-class probabilities.
"""

from __future__ import annotations

import logging

import numpy as np

from app.config import get_settings
from app.ml.qml_pca import amplitude_ready, ensure_pca_fitted, load_pca, transform_embedding
from app.ml.qml_params import load_params, n_qubits_for_pca

logger = logging.getLogger(__name__)

_last_backend: str = "none"
_cached_params: dict[str, np.ndarray] | None = None


def qml_backend_name() -> str:
    return _last_backend


def get_qml_params() -> dict[str, np.ndarray]:
    global _cached_params
    if _cached_params is None:
        _cached_params = load_params()
    return _cached_params


def reload_qml_params() -> dict[str, np.ndarray]:
    global _cached_params
    _cached_params = load_params()
    return _cached_params


def embedding_pca_features(entity_vec: np.ndarray) -> np.ndarray:
    """384-d entity embedding → PCA-reduced feature vector (default 8-d)."""
    return transform_embedding(entity_vec)


def embedding_similarity_features(
    entity_vec: np.ndarray,
    meaning_vectors: list[np.ndarray],
) -> np.ndarray:
    """Legacy cosine features — used only for classical fallback."""
    from app.semantic.embeddings import cosine_similarity, cosine_to_unit

    if not meaning_vectors:
        return np.array([], dtype=float)

    sims = np.array(
        [cosine_to_unit(cosine_similarity(entity_vec, mv)) for mv in meaning_vectors],
        dtype=float,
    )
    shifted = sims - float(sims.min()) + 1e-6
    return shifted / (shifted.sum() or 1.0)


def classical_similarity_classify(
    entity_vec: np.ndarray,
    meaning_vectors: list[np.ndarray],
) -> np.ndarray:
    sims = embedding_similarity_features(entity_vec, meaning_vectors)
    if sims.size == 0:
        return sims
    exp = np.exp(sims - sims.max())
    return exp / (exp.sum() or 1.0)


def _resolve_device(n_qubits: int):
    global _last_backend
    settings = get_settings()

    if settings.qiskit_enabled:
        try:
            import pennylane_qiskit  # noqa: F401

            _last_backend = "qiskit.aer"
            import pennylane as qml

            return qml.device("qiskit.aer", wires=n_qubits)
        except Exception as e:
            logger.warning("Qiskit backend unavailable (%s); using %s", e, settings.qml_device)

    _last_backend = settings.qml_device
    import pennylane as qml

    return qml.device(settings.qml_device, wires=n_qubits)


def _run_pca_entangled_classifier(
    entity_vec: np.ndarray,
    n_classes: int,
    context_strength: float,
) -> np.ndarray:
    import pennylane as qml

    params = get_qml_params()
    weights = params["entangle_weights"]
    n_qubits = n_qubits_for_pca()
    dev = _resolve_device(n_qubits)

    pca_features = embedding_pca_features(entity_vec)
    amplitudes = amplitude_ready(pca_features)

    @qml.qnode(dev)
    def circuit(amp, w, ctx):
        qml.AmplitudeEmbedding(amp, wires=range(n_qubits), normalize=True)
        scaled = w * (1.0 + ctx)
        qml.StronglyEntanglingLayers(scaled, wires=range(n_qubits))
        return qml.probs(wires=range(n_qubits))

    out = circuit(
        np.asarray(amplitudes, dtype=float),
        np.asarray(weights, dtype=float),
        float(context_strength),
    )
    k = min(n_classes, len(out))
    result = np.array(out[:k], dtype=float)
    result = np.clip(result, 0, None)
    return result / (result.sum() or 1.0)


def quantum_similarity_classify(
    entity_vec: np.ndarray,
    meaning_vectors: list[np.ndarray],
    context_strength: float = 0.0,
) -> np.ndarray:
    """
    Classify meaning hypotheses from PCA-reduced entity embedding features via QML.
    meaning_vectors define class count; discrimination uses entangled layers on PCA state.
    """
    settings = get_settings()
    n_classes = len(meaning_vectors)
    if n_classes == 0:
        return np.array([], dtype=float)

    if load_pca() is None:
        ensure_pca_fitted()

    if not settings.use_qml:
        return classical_similarity_classify(entity_vec, meaning_vectors)

    try:
        return _run_pca_entangled_classifier(
            entity_vec, n_classes, context_strength
        )
    except Exception as e:
        logger.warning("QML PCA classifier fallback to classical: %s", e)
        global _last_backend
        _last_backend = "classical-fallback"
        return classical_similarity_classify(entity_vec, meaning_vectors)
