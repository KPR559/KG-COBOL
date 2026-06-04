"""Analysis pipeline — delegates to workspace (no auto-loaded demo data)."""

from __future__ import annotations

from app.reasoning.impact_analysis import (
    analyze_impact,
    dependency_prediction,
    detect_duplicate_logic,
    discover_hidden_rules,
    modernization_suggestions,
)
from app.semantic.code_context import context_signals_for_field
from app.services.workspace import (
    clear_workspace,
    get_graph,
    get_source_files,
    ingest_files,
    workspace_status,
)

# re-export for main
__all__ = [
    "get_impact",
    "get_reasoning_reports",
    "get_variables",
    "get_context_presets",
    "get_all_entities",
    "get_entity_neighbors",
    "clear_workspace",
    "ingest_files",
    "workspace_status",
    "get_graph",
]


def get_impact(entity_name: str, context: dict) -> dict:
    kg = get_graph()
    result = analyze_impact(kg, entity_name, context, get_source_files())
    return result.model_dump()


def get_reasoning_reports() -> dict:
    kg = get_graph()
    sources = get_source_files()
    if not sources:
        return {
            "hidden_rules": [],
            "duplicates": [],
            "modernization": [],
            "dependency_predictions": [],
            "message": "No source files in workspace. Upload COBOL first.",
        }
    hub = kg.most_connected_variable() or ""
    return {
        "hidden_rules": discover_hidden_rules(sources),
        "duplicates": detect_duplicate_logic(sources),
        "modernization": modernization_suggestions(kg),
        "dependency_predictions": dependency_prediction(kg, hub) if hub else [],
    }


def get_variables() -> list[dict]:
    return get_graph().list_variables()


def get_context_presets(field_name: str) -> list[dict]:
    sources = get_source_files()
    if not sources:
        return [{"label": "Upload COBOL files to build context", "context": {}, "program_lines": []}]

    presets = [{"label": "No context (superposition)", "context": {}, "program_lines": []}]
    for sig in context_signals_for_field(sources, field_name):
        presets.append(
            {
                "label": sig["label"],
                "context": sig["context"],
                "program_lines": sig["program_lines"],
            }
        )
    return presets


def get_all_entities(entity_type: str | None = None) -> list[dict]:
    kg = get_graph()
    out = []
    for nid, data in kg.graph.nodes(data=True):
        etype = data.get("type", "unknown")
        if entity_type and etype != entity_type:
            continue
        out.append(
            {
                "id": nid,
                "name": data.get("label", nid),
                "type": etype,
                "source_file": data.get("source_file", ""),
            }
        )
    return sorted(out, key=lambda x: (x["type"], x["name"]))


def get_entity_neighbors(entity_name: str) -> dict:
    kg = get_graph()
    nids = kg.find_by_name(entity_name)
    if not nids:
        return {"entity": entity_name, "neighbors": []}
    neighbors = []
    seen = set()
    for nid in nids:
        for u, v, data in kg.graph.edges(nid, data=True):
            other = v if u == nid else u
            if other in seen:
                continue
            seen.add(other)
            odata = kg.graph.nodes.get(other, {})
            neighbors.append(
                {
                    "id": other,
                    "name": odata.get("label", other),
                    "type": odata.get("type"),
                    "relation": data.get("relation"),
                    "direction": "out" if u == nid else "in",
                }
            )
        for u, v, data in kg.graph.in_edges(nid, data=True):
            if u in seen:
                continue
            seen.add(u)
            odata = kg.graph.nodes.get(u, {})
            neighbors.append(
                {
                    "id": u,
                    "name": odata.get("label", u),
                    "type": odata.get("type"),
                    "relation": data.get("relation"),
                    "direction": "in",
                }
            )
    return {"entity": entity_name, "neighbors": neighbors}
