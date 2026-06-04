"""Ambiguity metrics and QML embedding-similarity classification."""

from __future__ import annotations

import math

import numpy as np

from app.config import get_settings


def normalized_entropy(probabilities: list[float]) -> float:
    probs = np.array(probabilities, dtype=float)
    probs = probs[probs > 0]
    if len(probs) <= 1:
        return 0.0
    probs = probs / probs.sum()
    n = len(probs)
    entropy = -float(np.sum(probs * np.log(probs + 1e-12)))
    return entropy / math.log(n)


def is_semantically_ambiguous(
    normalized: list[tuple[str, float, str]],
    *,
    ambiguity_score: float | None = None,
) -> bool:
    """
    True when confidence engine reports high ambiguity (replaces fixed margin/entropy only).
    """
    if len(normalized) < 2:
        return False

    if ambiguity_score is not None:
        return ambiguity_score >= get_settings().ambiguity_score_threshold

    from app.semantic.confidence_engine import compute_ambiguity_score
    from app.semantic.embeddings import embed_meaning

    meaning_vectors = [embed_meaning(lbl, cat) for lbl, _, cat in normalized]
    score, _, _ = compute_ambiguity_score(normalized, meaning_vectors)
    return score >= get_settings().ambiguity_score_threshold


def apply_qml_semantic_classification(
    normalized: list[tuple[str, float, str]],
    entity_vec: np.ndarray,
    meaning_vectors: list[np.ndarray],
    context_strength: float = 0.0,
) -> list[tuple[str, float, str]]:
    """Resolve competing meanings with the QML embedding-similarity classifier."""
    from app.ml.qml_semantic import quantum_similarity_classify

    classified = quantum_similarity_classify(
        entity_vec,
        meaning_vectors,
        context_strength=context_strength,
    )
    out = [
        (normalized[i][0], float(classified[i]), normalized[i][2])
        for i in range(len(normalized))
    ]
    total = sum(p for _, p, _ in out) or 1.0
    return [(label, round(p / total, 4), cat) for label, p, cat in out]
