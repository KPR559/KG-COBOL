"""
Hybrid semantic confidence engine — embedding + knowledge graph + context.

Confidence = w1·S_emb + w2·S_graph + w3·S_ctx  (weights sum to 1)

QML routes only when confidence is low AND ambiguity is high AND meanings compete.
"""

from __future__ import annotations

import math
import numpy as np

from app.config import get_settings
from app.models.schemas import ConfidenceBreakdown
from app.graph.graph_store import get_graph_store
from app.semantic.ambiguity import apply_qml_semantic_classification, normalized_entropy
from app.semantic.corpus_vocabulary import get_corpus
from app.semantic.embeddings import (
    cosine_similarity,
    cosine_to_unit,
    embed_entity,
    embed_meaning,
    get_vector,
    get_vector_for_label,
)
from app.semantic.token_analyzer import MeaningCandidate, infer_meanings_from_name, normalize_probabilities


def _weights() -> tuple[float, float, float]:
    s = get_settings()
    w1 = s.confidence_weight_embedding
    w2 = s.confidence_weight_graph
    w3 = s.confidence_weight_context
    total = w1 + w2 + w3 or 1.0
    return w1 / total, w2 / total, w3 / total


def embedding_similarity_signal(
    entity_vec: np.ndarray,
    normalized: list[tuple[str, float, str]],
    meaning_vectors: list[np.ndarray],
) -> float:
    """
    Weighted alignment between entity embedding and each meaning prototype embedding.
    High when the dominant meaning vector matches the entity vector in cosine space.
    """
    if not normalized or not meaning_vectors:
        return 0.5

    scores: list[float] = []
    for (_, prob, _), mvec in zip(normalized, meaning_vectors):
        raw = cosine_similarity(entity_vec, mvec)
        scores.append(prob * cosine_to_unit(raw))

    return float(np.clip(sum(scores), 0.0, 1.0))


def graph_similarity_signal(
    field_name: str,
    entity_vec: np.ndarray,
    *,
    hops: int = 1,
) -> float:
    """
    Mean cosine similarity between entity vector and 1-hop graph neighbors.
    Measures neighborhood cohesion in embedding space (structural + semantic).
    """
    kg = get_graph_store()
    nids = kg.find_by_name(field_name)
    if not nids:
        return 0.5

    best = 0.0
    for nid in nids:
        neighbors: set[str] = set()
        if hasattr(kg.graph, "successors"):
            neighbors.update(kg.graph.successors(nid))
            neighbors.update(kg.graph.predecessors(nid))
        if not neighbors:
            continue

        sims: list[float] = []
        for nb in neighbors:
            nb_vec = get_vector(nb)
            if nb_vec is None:
                nb_data = kg.graph.nodes.get(nb, {})
                nb_vec = embed_entity(
                    nb_data.get("label", nb),
                    nb_data.get("type", "entity"),
                    source_file=nb_data.get("source_file", ""),
                )
            sims.append(cosine_similarity(entity_vec, nb_vec))

        if sims:
            cohesion = float(np.mean(sims))
            best = max(best, cosine_to_unit(cohesion))

    return best if best > 0 else 0.5


def context_similarity_signal(
    field_name: str,
    entity_vec: np.ndarray,
    context: dict | None,
    normalized: list[tuple[str, float, str]],
    meaning_vectors: list[np.ndarray],
) -> float:
    """
    When user/source context is present: cosine(entity, context_text) blended with
    dominant-meaning alignment. Without context: corpus co-occurrence density prior.
    """
    from app.ml.huggingface_embeddings import embed_text

    if context:
        ctx_text = "COBOL execution context: " + "; ".join(
            f"{k}={v}" for k, v in sorted(context.items())
        )
        ctx_vec = embed_text(ctx_text)
        entity_ctx = cosine_to_unit(cosine_similarity(entity_vec, ctx_vec))

        if normalized and meaning_vectors:
            top_idx = max(range(len(normalized)), key=lambda i: normalized[i][1])
            meaning_ctx = cosine_to_unit(cosine_similarity(ctx_vec, meaning_vectors[top_idx]))
            return float(np.clip(0.55 * entity_ctx + 0.45 * meaning_ctx, 0.0, 1.0))
        return entity_ctx

    cooc = get_corpus().field_cooccurrence.get(field_name.upper(), {})
    if not cooc:
        return 0.55
    density = min(1.0, len(cooc) / 8.0)
    strength = min(1.0, sum(cooc.values()) / 20.0)
    return float(np.clip(0.45 + 0.35 * density + 0.20 * strength, 0.0, 1.0))


def compute_ambiguity_score(
    normalized: list[tuple[str, float, str]],
    meaning_vectors: list[np.ndarray],
) -> tuple[float, float, float]:
    """
    Returns (ambiguity_score, entropy, top_probability_gap).

    ambiguity_score ∈ [0,1] — fusion of entropy, probability competition, and
    meaning-embedding overlap (two meanings equally close in vector space).
    """
    if len(normalized) < 2:
        return 0.0, 0.0, 1.0

    probs = [p for _, p, _ in normalized]
    entropy = normalized_entropy(probs)
    sorted_probs = sorted(probs, reverse=True)
    p1, p2 = sorted_probs[0], sorted_probs[1]
    relative_gap = (p1 - p2) / (p1 + 1e-9)

    embed_overlap = 0.0
    if len(meaning_vectors) >= 2:
        embed_overlap = max(
            0.0,
            cosine_similarity(meaning_vectors[0], meaning_vectors[1]),
        )

    s = get_settings()
    ambiguity = (
        0.40 * entropy
        + 0.35 * (1.0 - relative_gap)
        + 0.25 * embed_overlap
    )
    ambiguity = float(np.clip(ambiguity, 0.0, 1.0))

    return ambiguity, entropy, relative_gap


def should_route_to_qml(
    breakdown: ConfidenceBreakdown,
    normalized: list[tuple[str, float, str]],
) -> tuple[bool, str]:
    s = get_settings()
    if not s.use_qml or len(normalized) < 2:
        return False, "single_meaning"

    if breakdown.ambiguity_score >= s.qml_extreme_ambiguity_override:
        return True, "extreme_ambiguity_override"

    if breakdown.combined_confidence >= s.confidence_threshold:
        return False, "confidence_above_threshold"

    if breakdown.ambiguity_score < s.ambiguity_score_threshold:
        return False, "ambiguity_below_threshold"

    probs = sorted((p for _, p, _ in normalized), reverse=True)
    if len(probs) >= 2 and (probs[0] - probs[1]) >= s.semantic_competition_margin:
        return False, "dominant_meaning_separated"

    return True, "low_confidence_competing_meanings"


def reweight_candidates_with_embeddings(
    candidates: list[MeaningCandidate],
    entity_vec: np.ndarray,
) -> list[MeaningCandidate]:
    """Blend structural weights with embedding alignment (softmax)."""
    if not candidates:
        return candidates

    raw_scores: list[float] = []
    for c in candidates:
        mvec = embed_meaning(c.label, c.category)
        align = cosine_to_unit(cosine_similarity(entity_vec, mvec))
        raw_scores.append(c.weight * (0.35 + 0.65 * align))

    arr = np.array(raw_scores, dtype=float)
    arr = np.exp(arr - arr.max())
    arr = arr / (arr.sum() or 1.0)

    return [
        MeaningCandidate(label=c.label, category=c.category, weight=float(w))
        for c, w in zip(candidates, arr)
    ]


def compute_confidence(
    field_name: str,
    *,
    context: dict | None = None,
    candidates: list[MeaningCandidate] | None = None,
) -> tuple[list[tuple[str, float, str]], ConfidenceBreakdown, list[np.ndarray], np.ndarray]:
    name = field_name.upper()
    s = get_settings()

    raw_candidates = candidates if candidates is not None else infer_meanings_from_name(name)
    kg = get_graph_store()
    entity_vec = get_vector_for_label(kg, name)
    if entity_vec is None:
        etype = "variable"
        for nid in kg.find_by_name(name):
            etype = kg.graph.nodes.get(nid, {}).get("type", etype)
            break
        entity_vec = embed_entity(name, etype)

    blended = reweight_candidates_with_embeddings(raw_candidates, entity_vec)
    normalized = normalize_probabilities(blended)
    meaning_vectors = [embed_meaning(lbl, cat) for lbl, _, cat in normalized]

    s_emb = embedding_similarity_signal(entity_vec, normalized, meaning_vectors)
    s_graph = graph_similarity_signal(name, entity_vec, hops=s.graph_neighbor_hops)
    s_ctx = context_similarity_signal(
        name, entity_vec, context, normalized, meaning_vectors
    )

    # Level 88 evidence & signal calculation
    conditions = kg.get_conditions_for_variable(name)
    from app.semantic.level88_semantics import infer_semantic_hints_from_conditions
    boosts = infer_semantic_hints_from_conditions(conditions)

    if conditions:
        w_emb, w_graph, w_ctx, w_l88 = 0.40, 0.25, 0.20, 0.15
        if boosts:
            alignment = sum(prob * boosts.get(cat, 0.0) for _, prob, cat in normalized)
            s_l88 = float(np.clip(alignment / 0.35, 0.0, 1.0))
            if s_l88 < 0.1:
                s_l88 = 0.5
        else:
            s_l88 = 0.5
    else:
        w_emb, w_graph, w_ctx, w_l88 = 0.45, 0.30, 0.25, 0.0
        s_l88 = 0.0

    combined = float(np.clip(
        w_emb * s_emb + w_graph * s_graph + w_ctx * s_ctx + w_l88 * s_l88,
        0.0, 1.0
    ))
    ambiguity, entropy, gap = compute_ambiguity_score(normalized, meaning_vectors)

    breakdown = ConfidenceBreakdown(
        embedding_similarity=round(s_emb, 4),
        graph_similarity=round(s_graph, 4),
        context_similarity=round(s_ctx, 4),
        level88_similarity=round(s_l88, 4),
        level88_evidence_count=len(conditions),
        combined_confidence=round(combined, 4),
        ambiguity_score=round(ambiguity, 4),
        meaning_entropy=round(entropy, 4),
        top_probability_gap=round(gap, 4),
        qml_recommended=False,
        weights={
            "embedding": w_emb,
            "graph": w_graph,
            "context": w_ctx,
            "level88": w_l88,
        },
    )

    qml, reason = should_route_to_qml(breakdown, normalized)
    breakdown.qml_recommended = qml
    breakdown.qml_reason = reason

    return normalized, breakdown, meaning_vectors, entity_vec


def score_rule_confidence(rule: dict) -> float:
    """AI-driven confidence for discovered business rules (replaces fixed heuristics)."""
    field = (rule.get("field") or "").strip()
    code = (rule.get("code") or "").strip()
    if not code and not field:
        return 0.5

    entity_vec = embed_entity(
        field or "RULE",
        "rule",
        code_snippet=code,
    )
    rule_type = rule.get("rule_type", "conditional")
    meaning_vec = embed_meaning(rule_type, "business-rule")

    s_emb = cosine_to_unit(cosine_similarity(entity_vec, meaning_vec))
    code_bonus = 0.08 if len(code) > 20 else 0.0
    field_bonus = 0.06 if field else 0.0
    return float(np.clip(s_emb + code_bonus + field_bonus, 0.0, 0.98))


def resolve_with_confidence(
    field_name: str,
    context: dict | None = None,
    *,
    collapsed: bool = False,
) -> tuple[list[tuple[str, float, str]], ConfidenceBreakdown, bool, dict]:
    """
    Full resolution path: confidence engine → optional QML similarity classifier.
    Returns (normalized_meanings, breakdown, qml_applied, explainability_trace).
    """
    from app.semantic.corpus_vocabulary import allowed_context_fields
    from app.semantic.token_analyzer import MeaningCandidate, tokenize_identifier

    name = field_name.upper()
    filtered_ctx = None
    if context:
        allowed = allowed_context_fields()
        filtered_ctx = {k.upper(): v for k, v in context.items() if k.upper() in allowed}

    candidates: list[MeaningCandidate] | None = None
    if filtered_ctx:
        base = infer_meanings_from_name(name)
        cooc = get_corpus().field_cooccurrence.get(name, {})
        adjusted: list[MeaningCandidate] = []
        for c in base:
            boost = 0.0
            for ctx_field in filtered_ctx:
                boost += cooc.get(ctx_field, 0) * 0.12
                for token in tokenize_identifier(ctx_field):
                    if token in tokenize_identifier(name):
                        boost += 0.15
            adjusted.append(
                MeaningCandidate(label=c.label, category=c.category, weight=c.weight + boost)
            )
        candidates = adjusted

    normalized, breakdown, meaning_vectors, entity_vec = compute_confidence(
        name, context=filtered_ctx, candidates=candidates
    )
    pre_qml = list(normalized)
    confidence_before = max((p for _, p, _ in pre_qml), default=0.0)

    qml_applied = False
    if breakdown.qml_recommended:
        ctx_strength = min(1.0, len(filtered_ctx or {}) * 0.25)
        normalized = apply_qml_semantic_classification(
            normalized,
            entity_vec,
            meaning_vectors,
            context_strength=ctx_strength,
        )
        qml_applied = True

    confidence_after = max((p for _, p, _ in normalized), default=0.0)
    trace = {
        "pre_qml_meanings": pre_qml,
        "post_qml_meanings": list(normalized),
        "confidence_before_qml": round(confidence_before, 4),
        "confidence_after_qml": round(confidence_after, 4),
        "confidence_gain": round(max(0.0, confidence_after - confidence_before), 4),
    }

    return normalized, breakdown, qml_applied, trace
