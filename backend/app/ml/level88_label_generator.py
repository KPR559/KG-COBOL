"""Level 88 QML label generator — extracts training labels from Level 88 definitions."""

from __future__ import annotations

from collections import defaultdict

from app.graph.graph_store import get_graph_store
from app.semantic.level88_semantics import infer_semantic_hints_from_conditions
from app.semantic.token_analyzer import infer_meanings_from_name


def generate_labels_from_level88() -> list[dict]:
    kg = get_graph_store()
    var_to_conds = defaultdict(list)

    if hasattr(kg, "_connected") and kg._connected:
        rows = kg._run(
            """
            MATCH (v:Entity {type: 'variable'})-[:HAS_CONDITION]->(c:Entity {type: 'condition_name'})
            RETURN v.name AS var_name, c.name AS cond_name
            """
        )
        for r in rows:
            var_to_conds[r["var_name"]].append(r["cond_name"])
    else:
        g = kg.graph
        for nid, data in g.nodes(data=True):
            if data.get("type") == "condition_name":
                parent = data.get("parent_variable")
                if parent:
                    var_to_conds[parent.upper()].append(data.get("label", nid))

    labels_out = []
    for var_name, conditions in var_to_conds.items():
        boosts = infer_semantic_hints_from_conditions(conditions)
        if not boosts:
            continue

        dominant_cat = max(boosts, key=boosts.get)

        candidates = infer_meanings_from_name(var_name)
        dominant_label = None
        for c in candidates:
            if c.category == dominant_cat:
                dominant_label = c.label
                break

        if not dominant_label:
            if dominant_cat == "status":
                dominant_label = "Status"
            elif dominant_cat == "classification":
                dominant_label = "Classification"
            elif dominant_cat == "control":
                dominant_label = "Control"
            elif dominant_cat == "metric":
                dominant_label = "Metric"
            elif dominant_cat == "temporal":
                dominant_label = "Temporal"
            elif dominant_cat == "identifier":
                dominant_label = "Identifier"
            else:
                dominant_label = dominant_cat.title()

        labels_out.append({
            "field": var_name,
            "dominant_label": dominant_label,
            "source": "level88"
        })

    return labels_out
