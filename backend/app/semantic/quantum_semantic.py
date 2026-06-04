"""Semantic resolution — hybrid confidence engine with selective QML routing."""

from __future__ import annotations

from app.config import get_settings
from app.models.schemas import ConfidenceBreakdown, SemanticMeaning, SemanticState
from app.semantic.confidence_engine import resolve_with_confidence
from app.semantic.corpus_vocabulary import get_corpus


def _candidates_to_meanings(
    normalized: list[tuple[str, float, str]],
) -> list[SemanticMeaning]:
    return [
        SemanticMeaning(label=label, probability=prob, category=cat)
        for label, prob, cat in normalized
    ]


def _state_from_resolution(
    name: str,
    normalized: list[tuple[str, float, str]],
    breakdown: ConfidenceBreakdown,
    *,
    collapsed: bool,
    qml_applied: bool,
    trace: dict | None = None,
) -> SemanticState:
    from app.graph.graph_store import get_graph_store
    from app.semantic.level88_semantics import infer_semantic_hints_from_conditions

    kg = get_graph_store()
    conditions = kg.get_conditions_for_variable(name)
    boosts = infer_semantic_hints_from_conditions(conditions)

    trace = trace or {}
    pre_qml = trace.get("pre_qml_meanings") or normalized
    post_qml = trace.get("post_qml_meanings") or normalized
    meanings = _candidates_to_meanings(normalized)
    pre_meanings = _candidates_to_meanings(pre_qml)
    post_meanings = _candidates_to_meanings(post_qml)
    dominant = max(meanings, key=lambda m: m.probability) if meanings else None
    return SemanticState(
        entity_id=name,
        entity_name=name,
        meanings=meanings,
        dominant=dominant.label if dominant else None,
        collapsed=collapsed,
        ambiguous=breakdown.ambiguity_score >= get_settings().ambiguity_score_threshold,
        qml_applied=qml_applied,
        confidence=breakdown.combined_confidence,
        confidence_breakdown=breakdown,
        pre_qml_meanings=pre_meanings,
        post_qml_meanings=post_meanings,
        confidence_before_qml=trace.get("confidence_before_qml"),
        confidence_after_qml=trace.get("confidence_after_qml"),
        confidence_gain=trace.get("confidence_gain"),
        level88_conditions=conditions,
        level88_boosts=boosts,
    )


def get_superposition(field_name: str) -> SemanticState:
    name = field_name.upper()
    if name not in get_corpus().identifiers and get_corpus().identifiers:
        return SemanticState(
            entity_id=name,
            entity_name=name,
            meanings=[
                SemanticMeaning(
                    label="Not present in current workspace corpus",
                    probability=1.0,
                    category="unknown",
                )
            ],
            dominant="Not in corpus",
            collapsed=False,
            ambiguous=False,
            qml_applied=False,
            confidence=0.0,
        )

    normalized, breakdown, qml_applied, trace = resolve_with_confidence(name, context=None, collapsed=False)
    return _state_from_resolution(
        name, normalized, breakdown, collapsed=False, qml_applied=qml_applied, trace=trace
    )


def collapse_state(field_name: str, context: dict) -> SemanticState:
    name = field_name.upper()
    normalized, breakdown, qml_applied, trace = resolve_with_confidence(
        name, context=context, collapsed=True
    )
    return _state_from_resolution(
        name, normalized, breakdown, collapsed=True, qml_applied=qml_applied, trace=trace
    )


def systems_from_graph_labels(program_labels: list[str], table_labels: list[str]) -> list[str]:
    systems: set[str] = set()
    for prog in program_labels:
        systems.add(f"{prog.replace('-', ' ').title()} Program")
    for tbl in table_labels:
        systems.add(f"{tbl.replace('-', ' ').title()} Data Store")
    return sorted(systems)
