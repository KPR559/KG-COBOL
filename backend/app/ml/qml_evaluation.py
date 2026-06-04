"""Evaluate QML classifier against human/business-labeled semantic pairs."""

from __future__ import annotations

import logging
from typing import Any

import numpy as np

from app.ml.qml_labels import load_labeled_pairs, teacher_probs_from_label
from app.ml.qml_semantic import classical_similarity_classify, quantum_similarity_classify
from app.semantic.embeddings import embed_entity, embed_meaning, get_vector_for_label
from app.semantic.token_analyzer import infer_meanings_from_name, normalize_probabilities
from app.graph.graph_store import get_graph_store

logger = logging.getLogger(__name__)


def evaluate_qml_classifier(*, use_qml: bool = True) -> dict[str, Any]:
    """
    Compare predictions to labeled pairs in qml_semantic_labels.json.
    Returns metrics; empty if no labels file.
    """
    pairs = load_labeled_pairs()
    if not pairs:
        return {"labeled_pairs": 0, "message": "No labels file or empty pairs"}

    kg = get_graph_store()
    top1 = 0
    kl_sum = 0.0
    n = 0
    details: list[dict[str, Any]] = []

    for pair in pairs:
        field = str(pair["field"]).upper()
        raw = infer_meanings_from_name(field)
        normalized = normalize_probabilities(raw)
        if len(normalized) < 1:
            continue

        labels = [lbl for lbl, _, _ in normalized]
        teacher = teacher_probs_from_label(pair, labels)
        if teacher is None:
            dominant = (pair.get("dominant_label") or "").strip()
            if dominant not in labels:
                continue
            teacher = np.zeros(len(labels), dtype=float)
            teacher[labels.index(dominant)] = 1.0

        entity_vec = get_vector_for_label(kg, field)
        if entity_vec is None:
            entity_vec = embed_entity(field, "variable")
        meaning_vecs = [embed_meaning(lbl, cat) for lbl, _, cat in normalized]

        if use_qml:
            pred = quantum_similarity_classify(entity_vec, meaning_vecs, context_strength=0.0)
        else:
            pred = classical_similarity_classify(entity_vec, meaning_vecs)

        pred = np.asarray(pred, dtype=float)
        pred = pred / (pred.sum() or 1.0)
        gold_idx = int(np.argmax(teacher))
        pred_idx = int(np.argmax(pred))
        if pred_idx == gold_idx:
            top1 += 1
        kl = float(np.sum(teacher * np.log((teacher + 1e-12) / (pred + 1e-12))))
        kl_sum += kl
        n += 1
        details.append(
            {
                "field": field,
                "gold": labels[gold_idx],
                "predicted": labels[pred_idx],
                "correct": pred_idx == gold_idx,
                "source": pair.get("source", "unknown"),
            }
        )

    try:
        from app.ml.qml_train import build_training_examples
        train_examples = build_training_examples()
    except Exception:
        train_examples = []

    human_labels = len(set(ex.field_name for ex in train_examples if ex.teacher_source == "human_label" and ex.field_name))
    level88_labels = len(set(ex.field_name for ex in train_examples if ex.teacher_source == "level88_label" and ex.field_name))
    embedding_labels = len(set(ex.field_name for ex in train_examples if ex.teacher_source == "embedding_teacher" and ex.field_name))
    synthetic_labels = sum(1 for ex in train_examples if ex.teacher_source == "synthetic")

    return {
        "labeled_pairs": n,
        "top1_accuracy": round(top1 / n, 4) if n else 0.0,
        "mean_kl": round(kl_sum / n, 4) if n else 0.0,
        "human_labels": human_labels,
        "level88_labels": level88_labels,
        "embedding_labels": embedding_labels,
        "synthetic_labels": synthetic_labels,
        "details": details,
    }


def main() -> None:
    import json

    report = evaluate_qml_classifier(use_qml=True)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
