"""
Train QML: PCA(embedding) → AmplitudeEmbedding → StronglyEntanglingLayers.

Teachers (priority):
  1. Human/business labels from qml_semantic_labels.json
  2. Embedding-engine reweighted distribution (prototype fallback)
"""

from __future__ import annotations

import logging
from typing import NamedTuple

import numpy as np

from app.config import get_settings
from app.ml.qml_labels import load_labeled_pairs, teacher_probs_from_label
from app.ml.qml_params import (
    default_entangle_weights,
    default_params,
    load_params,
    n_qubits_for_pca,
    params_path,
    save_params,
)
from app.ml.qml_pca import amplitude_ready, ensure_pca_fitted, transform_embedding

logger = logging.getLogger(__name__)


class TrainingExample(NamedTuple):
    entity_vec: np.ndarray
    target_probs: np.ndarray
    context_strength: float
    teacher_source: str
    field_name: str = ""


def _teacher_for_field(
    name: str,
    raw_candidates,
    entity_vec: np.ndarray,
    labels: list[str],
) -> tuple[np.ndarray, str]:
    from app.semantic.confidence_engine import reweight_candidates_with_embeddings
    from app.semantic.token_analyzer import normalize_probabilities
    from app.ml.level88_label_generator import generate_labels_from_level88

    # Priority 1: Human labels
    labeled = {str(p["field"]).upper(): p for p in load_labeled_pairs()}
    if name in labeled:
        custom = teacher_probs_from_label(labeled[name], labels)
        if custom is not None:
            return custom, "human_label"

    # Priority 2: Level 88 labels
    l88_labeled = {str(p["field"]).upper(): p for p in generate_labels_from_level88()}
    if name in l88_labeled:
        custom = teacher_probs_from_label(l88_labeled[name], labels)
        if custom is not None:
            return custom, "level88_label"

    # Priority 3: Embedding teacher
    teacher = normalize_probabilities(
        reweight_candidates_with_embeddings(raw_candidates, entity_vec)
    )
    tgt = np.array([p for _, p, _ in teacher], dtype=float)
    return tgt, "embedding_teacher"


def build_training_examples(
    *,
    synthetic_count: int = 24,
    context_levels: tuple[float, ...] = (0.0, 0.15, 0.35, 0.55),
) -> list[TrainingExample]:
    examples: list[TrainingExample] = []

    try:
        from app.semantic.corpus_vocabulary import get_corpus
        from app.semantic.embeddings import embed_entity, embed_meaning, get_vector_for_label
        from app.semantic.token_analyzer import infer_meanings_from_name, normalize_probabilities
        from app.graph.graph_store import get_graph_store

        corpus = get_corpus()
        kg = get_graph_store()

        for field in corpus.identifiers:
            name = field.upper()
            raw = infer_meanings_from_name(name)
            structural = normalize_probabilities(raw)
            if len(structural) < 2:
                continue

            entity_vec = get_vector_for_label(kg, name)
            if entity_vec is None:
                etype = "variable"
                for nid in kg.find_by_name(name):
                    etype = kg.graph.nodes.get(nid, {}).get("type", etype)
                    break
                entity_vec = embed_entity(name, etype)

            labels = [lbl for lbl, _, _ in structural]
            tgt, source = _teacher_for_field(name, raw, entity_vec, labels)

            for ctx in context_levels:
                examples.append(
                    TrainingExample(
                        np.asarray(entity_vec, dtype=float),
                        tgt,
                        ctx,
                        source,
                        name,
                    )
                )
    except Exception as e:
        logger.warning("Corpus QML training examples skipped (%s)", e)

    rng = np.random.default_rng(42)
    dim = 384
    try:
        from app.semantic.embeddings import embed_entity

        dim = len(embed_entity("PROBE", "variable"))
    except Exception:
        pass

    for _ in range(synthetic_count):
        entity = rng.standard_normal(dim).astype(float)
        entity /= np.linalg.norm(entity) + 1e-9
        tgt = rng.dirichlet(np.ones(4)).astype(float)
        ctx = float(rng.uniform(0.0, 0.6))
        examples.append(TrainingExample(entity, tgt, ctx, "synthetic", ""))

    return examples


def train_qml_params(
    examples: list[TrainingExample] | None = None,
    *,
    steps: int | None = None,
) -> dict[str, np.ndarray]:
    settings = get_settings()
    train_steps = steps if steps is not None else settings.qml_train_steps
    batch = examples if examples is not None else build_training_examples()
    ensure_pca_fitted(force=True)
    n_qubits = n_qubits_for_pca()

    if not batch:
        logger.warning("No QML training examples; saving default parameters")
        d = default_params()
        save_params(d["entangle_weights"])
        return d

    import pennylane as qml

    dev = qml.device("default.qubit", wires=n_qubits)
    n_layers = settings.qml_entangle_layers
    weights = qml.numpy.array(
        default_entangle_weights(n_layers, n_qubits), requires_grad=True
    )

    @qml.qnode(dev)
    def circuit(amp, w, ctx):
        qml.AmplitudeEmbedding(amp, wires=range(n_qubits), normalize=True)
        qml.StronglyEntanglingLayers(w * (1.0 + ctx), wires=range(n_qubits))
        return qml.probs(wires=range(n_qubits))

    def kl_slice(pred, target, n_active: int):
        p = pred[:n_active]
        t = target[:n_active]
        p = p / (qml.math.sum(p) + 1e-12)
        t = t / (qml.math.sum(t) + 1e-12)
        return qml.math.sum(t * qml.math.log((t + 1e-12) / (p + 1e-12)))

    def loss_fn(w):
        total = 0.0
        for ex in batch:
            pca_feat = transform_embedding(ex.entity_vec)
            amp = amplitude_ready(pca_feat)
            n_active = len(ex.target_probs)
            out = circuit(
                qml.numpy.array(amp, dtype=float),
                w,
                float(ex.context_strength),
            )
            total = total + kl_slice(
                out, qml.numpy.array(ex.target_probs, dtype=float), n_active
            )
        return total / len(batch)

    opt = qml.GradientDescentOptimizer(stepsize=0.08)
    last_loss = 0.0

    for step in range(train_steps):
        weights = opt.step(loss_fn, weights)
        if step == 0 or (step + 1) % max(1, train_steps // 5) == 0 or step == train_steps - 1:
            last_loss = float(loss_fn(weights))

    weights_np = np.asarray(weights, dtype=float)
    save_params(weights_np)

    labeled = sum(1 for ex in batch if ex.teacher_source == "human_label")
    logger.info(
        "QML trained (%d steps, %d examples, %d human labels, loss=%.4f) → %s",
        train_steps,
        len(batch),
        labeled,
        last_loss,
        params_path(),
    )
    return {"entangle_weights": weights_np}


def ensure_trained_params(*, force: bool = False, steps: int | None = None) -> dict[str, np.ndarray]:
    from app.ml.qml_pca import clear_pca_cache, load_pca, pca_path
    from app.ml.qml_semantic import reload_qml_params

    settings = get_settings()
    path = params_path()
    pca_ok = pca_path().is_file()

    if path.is_file() and pca_ok and not force:
        params = load_params()
        reload_qml_params()
        return params

    if not settings.qml_auto_train_on_ingest and not force:
        ensure_pca_fitted(force=False)
        params = default_params()
        reload_qml_params()
        return params

    clear_pca_cache()
    params = train_qml_params(steps=steps)
    reload_qml_params()
    return params


def main() -> None:
    import argparse

    from app.ml.qml_evaluation import evaluate_qml_classifier

    parser = argparse.ArgumentParser(description="Train QML PCA + entangling classifier")
    parser.add_argument("--steps", type=int, default=None)
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--eval", action="store_true", help="Run label-file evaluation after train")
    args = parser.parse_args()
    ensure_trained_params(force=args.force, steps=args.steps)
    params = load_params()
    print(f"Saved {params_path()}")
    print(f"entangle_weights shape={params['entangle_weights'].shape}")
    if args.eval:
        import json

        print(json.dumps(evaluate_qml_classifier(), indent=2))


if __name__ == "__main__":
    main()
