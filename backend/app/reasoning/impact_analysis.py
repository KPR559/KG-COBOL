"""Intelligent reasoning driven by graph structure and parsed source — no mocked mappings."""

from __future__ import annotations

import re
from collections import defaultdict

import networkx as nx

from app.graph.knowledge_graph import KnowledgeGraph
from app.models.schemas import ImpactResult
from app.semantic.code_context import (
    co_occurring_fields,
    extract_conditions,
    lines_referencing_field,
)
from app.semantic.quantum_semantic import (
    collapse_state,
    get_superposition,
    systems_from_graph_labels,
)

RE_IF_GENERIC = re.compile(
    r"IF\s+([\w-]+)\s*(=|<>|>|<|>=|<=)\s*(?:[\"']([^\"']*)[\"']|(\S+))",
    re.I,
)
RE_MOVE_GENERIC = re.compile(r"MOVE\s+([\w-]+)\s+TO\s+([\w-]+)", re.I)
RE_COMPUTE = re.compile(r"(COMPUTE|ADD|SUBTRACT|MULTIPLY|DIVIDE)\s+", re.I)
RE_CALL = re.compile(r"CALL\s+[\"']?([\w-]+)[\"']?", re.I)


def _collect_impact_programs(kg: KnowledgeGraph, entity_name: str) -> list[str]:
    programs: set[str] = set()
    for nid in kg.find_by_name(entity_name):
        for pred in kg.graph.predecessors(nid):
            data = kg.graph.nodes.get(pred, {})
            if data.get("type") == "program":
                programs.add(data.get("label", pred))
        programs.update(kg.downstream_impact(nid))
    return sorted(programs)


def _related_tables_and_files(kg: KnowledgeGraph, program_names: set[str]) -> tuple[list[str], list[str]]:
    tables: set[str] = set()
    files: set[str] = set()
    for nid, data in kg.graph.nodes(data=True):
        if data.get("type") != "program":
            continue
        if data.get("label") not in program_names:
            continue
        for _, target, edge_data in kg.graph.out_edges(nid, data=True):
            tdata = kg.graph.nodes.get(target, {})
            rel = edge_data.get("relation", "")
            label = tdata.get("label", "")
            if tdata.get("type") == "table":
                tables.add(label)
            elif tdata.get("type") == "file" and rel in ("reads", "writes"):
                files.add(label)
    return sorted(tables), sorted(files)


def analyze_impact(
    kg: KnowledgeGraph,
    entity_name: str,
    context: dict | None = None,
    source_files: dict[str, str] | None = None,
) -> ImpactResult:
    ctx = context or {}
    semantic = collapse_state(entity_name, ctx) if ctx else get_superposition(entity_name)

    programs = _collect_impact_programs(kg, entity_name)
    prog_set = set(programs)
    tables, files = _related_tables_and_files(kg, prog_set)

    systems = systems_from_graph_labels(programs, tables + files)

    reasoning = [
        f"Graph traversal found {len(programs)} program(s) using or depending on '{entity_name}'.",
        f"Related data targets: {len(tables)} table(s), {len(files)} file(s).",
        f"Semantic state has {len(semantic.meanings)} meaning(s); dominant: {semantic.dominant}.",
    ]

    if source_files:
        co = co_occurring_fields(source_files, entity_name)
        if co:
            top_co = sorted(co.items(), key=lambda x: x[1], reverse=True)[:5]
            reasoning.append(
                "Co-occurring fields in source: "
                + ", ".join(f"{f}({n})" for f, n in top_co)
            )

    if ctx:
        reasoning.append(f"Context variables applied: {list(ctx.keys())} — semantic state collapsed.")

    conditions = kg.get_conditions_for_variable(entity_name)
    if conditions:
        l88_rules = extract_business_rules_from_level88()
        for r in l88_rules:
            if r["field"] == entity_name.upper():
                reasoning.append(r["description"])

    return ImpactResult(
        entity=entity_name,
        affected_programs=programs,
        affected_systems=systems,
        semantic_state=semantic,
        reasoning=reasoning,
    )


def discover_hidden_rules(source_files: dict[str, str]) -> list[dict]:
    """Detect conditional and procedural rules from any parsed COBOL."""
    rules: list[dict] = []
    seen: set[str] = set()

    for fname, content in source_files.items():
        for line_no, line in enumerate(content.splitlines(), 1):
            stripped = line.strip()
            if not stripped or stripped.startswith("*"):
                continue

            m = RE_IF_GENERIC.search(stripped)
            if m:
                field, op, val = m.group(1), m.group(2), (m.group(3) or m.group(4) or "")
                rule_type = _classify_rule(field, op, val)
                key = f"{fname}:{line_no}:{stripped}"
                if key not in seen:
                    seen.add(key)
                    rules.append(
                        {
                            "file": fname,
                            "line": line_no,
                            "code": stripped,
                            "rule_type": rule_type,
                            "field": field.upper(),
                            "confidence": None,
                        }
                    )
                continue

            m = RE_MOVE_GENERIC.search(stripped)
            if m:
                src, tgt = m.group(1).upper(), m.group(2).upper()
                key = f"move:{fname}:{stripped}"
                if key not in seen:
                    seen.add(key)
                    rules.append(
                        {
                            "file": fname,
                            "line": line_no,
                            "code": stripped,
                            "rule_type": f"Data flow: {src} → {tgt}",
                            "field": src,
                            "confidence": None,
                        }
                    )

            if RE_COMPUTE.search(stripped) or RE_CALL.search(stripped):
                key = f"proc:{fname}:{stripped}"
                if key not in seen:
                    seen.add(key)
                    call_m = RE_CALL.search(stripped)
                    rule_type = (
                        f"External call to {call_m.group(1)}"
                        if call_m
                        else "Arithmetic / compute rule"
                    )
                    rules.append(
                        {
                            "file": fname,
                            "line": line_no,
                            "code": stripped,
                            "rule_type": rule_type,
                            "field": "",
                            "confidence": None,
                        }
                    )

    from app.semantic.confidence_engine import score_rule_confidence

    for rule in rules:
        rule["confidence"] = round(score_rule_confidence(rule), 4)

    rules.extend(extract_business_rules_from_level88())

    return sorted(rules, key=lambda r: (r["file"], r["line"]))


def _classify_rule(field: str, operator: str, value: str) -> str:
    from app.semantic.token_analyzer import infer_meanings_from_name

    meanings = infer_meanings_from_name(field)
    domain = meanings[0].category if meanings else "conditional"
    op_text = {"=": "equals", ">": "exceeds", ">=": "meets minimum", "<": "below", "<=": "at most"}.get(
        operator, operator
    )
    val_part = f' "{value}"' if value else ""
    return f"{domain.title()} condition: {field.upper()} {op_text}{val_part}"


def detect_duplicate_logic(source_files: dict[str, str]) -> list[dict]:
    """Find identical MOVE/IF/PERFORM lines repeated across files."""
    snippets: dict[str, list[str]] = defaultdict(list)

    for fname, content in source_files.items():
        for line in content.splitlines():
            stripped = line.strip().upper()
            if stripped.startswith(("MOVE ", "IF ", "PERFORM ", "CALL ")):
                snippets[stripped].append(fname)

    duplicates = []
    for snippet, files in snippets.items():
        unique = sorted(set(files))
        if len(unique) > 1:
            duplicates.append(
                {
                    "logic": snippet,
                    "programs": unique,
                    "occurrences": len(files),
                    "severity": "high" if len(unique) >= 3 else "medium",
                }
            )
    return sorted(duplicates, key=lambda d: -d["occurrences"])


def modernization_suggestions(kg: KnowledgeGraph) -> list[dict]:
    """Suggestions from graph coupling metrics."""
    suggestions = []
    for nid, data in kg.graph.nodes(data=True):
        if data.get("type") != "program":
            continue
        name = data.get("label", nid)
        in_deg = kg.graph.in_degree(nid)
        out_deg = kg.graph.out_degree(nid)
        coupling = in_deg + out_deg

        if coupling >= 5:
            priority = "high"
            reason = f"high coupling ({coupling} graph edges)"
        elif coupling >= 2:
            priority = "medium"
            reason = f"moderate coupling ({coupling} edges)"
        else:
            priority = "low"
            reason = "isolated or leaf program"

        callee_count = sum(
            1
            for _, t, d in kg.graph.out_edges(nid, data=True)
            if d.get("relation") == "calls"
            and kg.graph.nodes.get(t, {}).get("type") == "program"
        )

        suggestions.append(
            {
                "program": name,
                "suggestion": (
                    f"Consider extracting {name}: {reason}, "
                    f"{callee_count} direct CALL target(s), "
                    f"{in_deg} inbound and {out_deg} outbound dependencies."
                ),
                "priority": priority,
                "metrics": {
                    "in_degree": in_deg,
                    "out_degree": out_deg,
                    "call_count": callee_count,
                },
            }
        )
    return sorted(suggestions, key=lambda s: {"high": 0, "medium": 1, "low": 2}[s["priority"]])


def dependency_prediction(kg: KnowledgeGraph, entity_name: str) -> list[dict]:
    """Predict related entities via graph neighbors and transitive reachability."""
    predictions = []
    seen: set[str] = set()
    for nid in kg.find_by_name(entity_name):
        label = kg.graph.nodes[nid].get("label", nid)
        related_ids = set(nx.descendants(kg.graph, nid)) | set(nx.ancestors(kg.graph, nid))
        for rid in related_ids:
            if rid in seen:
                continue
            seen.add(rid)
            ddata = kg.graph.nodes.get(rid, {})
            predictions.append(
                {
                    "from": label,
                    "target": ddata.get("label", rid),
                    "type": ddata.get("type", "unknown"),
                    "relation_path": "graph-linked",
                }
            )
    return predictions[:50]


def extract_business_rules_from_level88() -> list[dict]:
    from app.graph.graph_store import get_graph_store
    kg = get_graph_store()
    
    var_to_conds = defaultdict(list)
    
    if hasattr(kg, "_connected") and kg._connected:
        rows = kg._run(
            """
            MATCH (v:Entity {type: 'variable'})-[:HAS_CONDITION]->(c:Entity {type: 'condition_name'})
            RETURN v.name AS var_name, c.name AS cond_name, c.values AS val, c.source_file AS file
            """
        )
        for r in rows:
            var_to_conds[r["var_name"]].append({
                "name": r["cond_name"],
                "value": r.get("val") or "",
                "file": r.get("file") or "workspace"
            })
    else:
        g = kg.graph
        for nid, data in g.nodes(data=True):
            if data.get("type") == "condition_name":
                parent = data.get("parent_variable")
                if parent:
                    parent_upper = parent.upper()
                    var_to_conds[parent_upper].append({
                        "name": data.get("label", nid),
                        "value": data.get("values") or "",
                        "file": data.get("source_file") or "workspace"
                    })
                    
    rules = []
    for var, conds in var_to_conds.items():
        if not conds:
            continue
        
        conds = sorted(conds, key=lambda x: x["name"])
        
        words = []
        for word in var.split("-"):
            if word in ("CD", "CODE", "FLG", "FLAG"):
                continue
            if word == "ACCT":
                words.append("Account")
            elif word == "STAT":
                words.append("Status")
            elif word == "CUST":
                words.append("Customer")
            else:
                words.append(word.title())
        var_display = " ".join(words) or var.title()
        
        rule_desc = f"Business Rule:\n{var_display} may be:\n"
        for c in conds:
            cond_display = c["name"].replace("-", " ").title()
            rule_desc += f"* {cond_display}\n"
            
        rule_desc = rule_desc.strip()
        
        rules.append({
            "file": conds[0]["file"],
            "line": 88,
            "code": rule_desc,
            "rule_type": "Business Rule",
            "field": var,
            "confidence": 0.95,
            "description": rule_desc
        })
        
    return rules
