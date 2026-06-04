"""Executive dashboard metrics — semantic intelligence, QML impact, risk, redundancy."""

from __future__ import annotations

from collections import defaultdict

from app.config import get_settings
from app.graph.graph_store import get_graph_store
from app.semantic.confidence_engine import compute_confidence
from app.semantic.corpus_vocabulary import get_corpus
from app.semantic.embeddings import cosine_similarity, cosine_to_unit, embed_entity, get_vector_for_label
from app.semantic.ambiguity import apply_qml_semantic_classification
from app.services.pipeline import get_reasoning_reports
from app.services.workspace import get_source_files, workspace_status

DEPENDENCY_RELATIONS = frozenset(
    {"calls", "performs", "uses", "depends", "reads", "writes", "copies"}
)

DOMAIN_SERVICE_MAP = {
    "CUST": "Customer",
    "CUSTOMER": "Customer",
    "LOAN": "Lending",
    "PAY": "Payment",
    "PAYMENT": "Payment",
    "ACCT": "Account",
    "ACCOUNT": "Account",
    "BAL": "Account",
    "RISK": "Risk",
    "CC": "Credit Card",
    "CARD": "Credit Card",
    "MAINT": "Maintenance",
}


def _clean_name(value: str = "") -> str:
    return value.split(":")[-1] if ":" in value else value


def _dependency_breakdown(edges: list[dict]) -> dict[str, int]:
    buckets = {
        "program_calls": 0,
        "data_access": 0,
        "copybook_usage": 0,
        "external_calls": 0,
    }
    for edge in edges:
        rel = edge.get("relation", "")
        src = _clean_name(edge.get("source", ""))
        tgt = _clean_name(edge.get("target", ""))
        if rel in ("calls", "performs"):
            if "EXT" in src.upper() or "EXT" in tgt.upper():
                buckets["external_calls"] += 1
            else:
                buckets["program_calls"] += 1
        elif rel in ("copies", "uses"):
            buckets["copybook_usage"] += 1
        elif rel in ("reads", "writes", "depends"):
            buckets["data_access"] += 1
    return buckets


def _scan_semantic_intelligence(identifiers: list[str]) -> dict:
    settings = get_settings()
    ambiguous = 0
    qml_resolved = 0
    ai_resolved = 0
    confidences: list[float] = []
    qml_gains: list[float] = []
    ambiguities: list[float] = []
    max_ambiguous: tuple[str, float] = ("", 0.0)
    max_confident: tuple[str, float] = ("", 0.0)

    for name in identifiers:
        normalized, breakdown, meaning_vectors, entity_vec = compute_confidence(name)
        conf = breakdown.combined_confidence
        ambiguities.append(breakdown.ambiguity_score)
        confidences.append(conf)
        if breakdown.ambiguity_score > max_ambiguous[1]:
            max_ambiguous = (name, breakdown.ambiguity_score)
        if conf > max_confident[1]:
            max_confident = (name, conf)

        if breakdown.ambiguity_score >= settings.ambiguity_score_threshold:
            ambiguous += 1

        if breakdown.qml_recommended:
            before_max = max((p for _, p, _ in normalized), default=0.0)
            normalized = apply_qml_semantic_classification(
                normalized,
                entity_vec,
                meaning_vectors,
                context_strength=0.0,
            )
            after_max = max((p for _, p, _ in normalized), default=0.0)
            qml_resolved += 1
            qml_gains.append(max(0.0, (after_max - before_max) * 100))
        elif conf >= settings.confidence_threshold:
            ai_resolved += 1

    total = len(identifiers) or 1
    dist = {"high": 0, "medium": 0, "low": 0}
    for c in confidences:
        if c >= 0.75:
            dist["high"] += 1
        elif c >= 0.55:
            dist["medium"] += 1
        else:
            dist["low"] += 1

    return {
        "semantic_entities": len(identifiers),
        "ambiguous_entities": ambiguous,
        "resolved_by_ai": ai_resolved,
        "resolved_by_qml": qml_resolved,
        "confidence_average": round(sum(confidences) / total, 4) if confidences else 0.0,
        "confidence_distribution": {
            "high_pct": round(100 * dist["high"] / total, 1),
            "medium_pct": round(100 * dist["medium"] / total, 1),
            "low_pct": round(100 * dist["low"] / total, 1),
        },
        "qml_assisted_resolutions": qml_resolved,
        "qml_avg_confidence_gain_pct": round(sum(qml_gains) / len(qml_gains), 1) if qml_gains else 0.0,
        "qml_trigger_rate_pct": round(100 * qml_resolved / total, 1),
        "avg_ambiguity_score": round(sum(ambiguities) / total, 4) if ambiguities else 0.0,
        "most_ambiguous_entity": {
            "name": max_ambiguous[0],
            "ambiguity_score": round(max_ambiguous[1], 4),
        },
        "highest_confidence_entity": {
            "name": max_confident[0],
            "confidence": round(max_confident[1], 4),
        },
    }


def _semantic_redundancy_findings(max_pairs: int = 8) -> list[dict]:
    kg = get_graph_store()
    labels: list[str] = []
    vectors: dict[str, object] = {}

    for _nid, data in kg.graph.nodes(data=True):
        if data.get("type") != "variable":
            continue
        label = (data.get("label") or "").upper()
        if not label or label in vectors:
            continue
        vec = get_vector_for_label(kg, label)
        if vec is None:
            vec = embed_entity(label, "variable")
        labels.append(label)
        vectors[label] = vec

    findings: list[dict] = []
    for i, a in enumerate(labels):
        for b in labels[i + 1 :]:
            sim = cosine_to_unit(cosine_similarity(vectors[a], vectors[b]))
            if sim < 0.88:
                continue
            findings.append(
                {
                    "a": a,
                    "b": b,
                    "confidence": round(sim, 4),
                    "confidence_pct": round(sim * 100, 1),
                    "note": "Potential duplicate business concept",
                }
            )

    return sorted(findings, key=lambda x: -x["confidence"])[:max_pairs]


def _recommended_services(programs: list[str]) -> list[str]:
    services: dict[str, int] = defaultdict(int)
    for prog in programs:
        token = prog.split("-")[0].upper()
        if token in DOMAIN_SERVICE_MAP:
            services[DOMAIN_SERVICE_MAP[token]] += 1
        else:
            for key, name in DOMAIN_SERVICE_MAP.items():
                if key in prog.upper():
                    services[name] += 1
                    break
    ranked = sorted(services.items(), key=lambda x: -x[1])
    return [name for name, _ in ranked[:5]]


def _risk_score(
    *,
    programs: int,
    dependencies: int,
    rules: int,
    external_calls: int,
    modernization_high: int,
) -> int:
    if programs <= 0:
        return 0
    dep_density = dependencies / max(programs * 8, 1)
    rule_density = rules / max(programs * 3, 1)
    ext_density = external_calls / max(programs, 1)
    mod_pressure = modernization_high / max(programs * 0.2, 1)
    raw = (
        30 * min(1.0, dep_density)
        + 25 * min(1.0, rule_density)
        + 25 * min(1.0, ext_density)
        + 20 * min(1.0, mod_pressure)
    )
    return min(100, round(raw))


def _get_level88_metrics() -> dict:
    from app.graph.graph_store import get_graph_store
    from app.ml.level88_label_generator import generate_labels_from_level88

    kg = get_graph_store()
    variables_with_l88 = set()
    total_conditions = 0
    
    if hasattr(kg, "_connected") and kg._connected:
        rows = kg._run(
            """
            MATCH (v:Entity {type: 'variable'})-[:HAS_CONDITION]->(c:Entity {type: 'condition_name'})
            RETURN count(c) AS cond_count, count(DISTINCT v) AS var_count
            """
        )
        if rows:
            total_conditions = rows[0].get("cond_count") or 0
            variables_count = rows[0].get("var_count") or 0
        else:
            variables_count = 0
    else:
        g = kg.graph
        for nid, data in g.nodes(data=True):
            if data.get("type") == "condition_name":
                total_conditions += 1
                parent = data.get("parent_variable")
                if parent:
                    variables_with_l88.add(parent.upper())
        variables_count = len(variables_with_l88)

    try:
        qml_labels = generate_labels_from_level88()
        qml_labels_count = len(qml_labels)
    except Exception:
        qml_labels_count = 0

    return {
        "variables_with_level88": variables_count,
        "total_level88_conditions": total_conditions,
        "variables_benefiting": variables_count,
        "qml_labels_generated": qml_labels_count,
    }


def build_dashboard_summary() -> dict:
    kg = get_graph_store()
    graph_resp = kg.to_response()
    stats = dict(graph_resp.stats or {})
    edges = [e.model_dump() for e in graph_resp.edges]
    ws = workspace_status()
    reasoning = get_reasoning_reports()
    settings = get_settings()

    programs = int(stats.get("programs", 0))
    copybooks = int(stats.get("copybooks", 0))
    variables = int(stats.get("variables", 0))
    rules = len(reasoning.get("hidden_rules") or [])
    dependencies = sum(1 for e in edges if e.get("relation") in DEPENDENCY_RELATIONS)
    dep_buckets = _dependency_breakdown(edges)

    identifiers = sorted(get_corpus().identifiers) or []
    if not identifiers and variables:
        identifiers = [
            (d.get("label") or "").upper()
            for _, d in kg.graph.nodes(data=True)
            if d.get("type") == "variable" and d.get("label")
        ][:200]

    semantic = _scan_semantic_intelligence(identifiers) if identifiers else {
        "semantic_entities": 0,
        "ambiguous_entities": 0,
        "resolved_by_ai": 0,
        "resolved_by_qml": 0,
        "confidence_average": 0.0,
        "confidence_distribution": {"high_pct": 0, "medium_pct": 0, "low_pct": 0},
        "qml_assisted_resolutions": 0,
        "qml_avg_confidence_gain_pct": 0.0,
        "qml_trigger_rate_pct": 0.0,
        "avg_ambiguity_score": 0.0,
        "most_ambiguous_entity": {"name": "", "ambiguity_score": 0.0},
        "highest_confidence_entity": {"name": "", "confidence": 0.0},
    }

    modernization = reasoning.get("modernization") or []
    mod_high = sum(1 for m in modernization if m.get("priority") == "high")
    program_names = [
        (d.get("label") or "")
        for _, d in kg.graph.nodes(data=True)
        if d.get("type") == "program"
    ]

    w1 = settings.confidence_weight_embedding
    w2 = settings.confidence_weight_graph
    w3 = settings.confidence_weight_context
    total_w = w1 + w2 + w3 or 1.0

    top_programs: list[dict] = []
    counts: dict[str, int] = defaultdict(int)
    for edge in edges:
        if edge.get("relation") not in DEPENDENCY_RELATIONS:
            continue
        for key in ("source", "target"):
            val = edge.get(key, "")
            if str(val).startswith("program:"):
                name = _clean_name(val)
                counts[name] += 1
    for name, count in sorted(counts.items(), key=lambda x: -x[1])[:5]:
        top_programs.append({"name": name, "links": count})

    return {
        "business_impact": {
            "programs": programs,
            "copybooks": copybooks,
            "rules": rules,
            "dependencies": dependencies,
            "variables": variables,
        },
        "semantic_intelligence": semantic,
        "confidence_breakdown": {
            "embedding_pct": round(100 * w1 / total_w, 1),
            "graph_pct": round(100 * w2 / total_w, 1),
            "context_pct": round(100 * w3 / total_w, 1),
        },
        "level88_metrics": _get_level88_metrics(),
        "risk_score": _risk_score(
            programs=programs,
            dependencies=dependencies,
            rules=rules,
            external_calls=dep_buckets["external_calls"],
            modernization_high=mod_high,
        ),
        "dependency_overview": {
            "total": dependencies,
            "breakdown": dep_buckets,
        },
        "executive_summary": {
            "programs": programs,
            "dependencies": dependencies,
            "business_rules": rules,
            "high_risk_modules": mod_high,
            "recommended_services": _recommended_services(program_names),
        },
        "top_connected_programs": top_programs,
        "semantic_redundancy": _semantic_redundancy_findings(),
        "modernization_count": len(modernization),
        "stack": ws.get("stack", {}),
        "last_ingest": ws.get("last_ingest"),
        "file_count": ws.get("file_count", 0),
        "has_workspace": bool(get_source_files()),
    }
