"""Louvain community detection for knowledge-graph exploration."""

from __future__ import annotations

from collections import Counter

import networkx as nx
from networkx.algorithms import community

from app.models.schemas import GraphNode, GraphResponse
from app.config import get_settings
from app.semantic.confidence_engine import resolve_with_confidence


def _community_label(members: set[str], graph: nx.MultiDiGraph) -> str:
    programs: list[str] = []
    for nid in members:
        data = graph.nodes.get(nid, {})
        if data.get("type") == "program":
            programs.append(data.get("label", nid))
    if programs:
        return programs[0]
    labels = [graph.nodes.get(nid, {}).get("label", "") for nid in members]
    prefix = Counter()
    for label in labels:
        part = (label or "").split("-")[0]
        if len(part) > 1:
            prefix[part.upper()] += 1
    if prefix:
        return f"{prefix.most_common(1)[0][0]} cluster"
    return "Isolated cluster"


def _resolve_graph(kg, resp: GraphResponse | None = None) -> nx.MultiDiGraph:
    """Use in-memory graph, or build one from API nodes when Neo4j store is empty locally."""
    graph = kg.graph
    if graph.number_of_nodes() > 0:
        return graph

    if resp is None:
        resp = kg.to_response()

    built = nx.MultiDiGraph()
    for node in resp.nodes:
        built.add_node(
            node.id,
            label=node.label,
            type=node.type,
            **node.properties,
        )
    for edge in resp.edges:
        if built.has_node(edge.source) and built.has_node(edge.target):
            built.add_edge(
                edge.source,
                edge.target,
                key=edge.id,
                relation=edge.relation,
            )
    return built


def compute_communities(kg, resp: GraphResponse | None = None) -> tuple[list[dict], dict[str, int], float]:
    graph = _resolve_graph(kg, resp)
    if graph.number_of_nodes() == 0:
        return [], {}, 0.0

    undirected = nx.Graph()
    for u, v, _key in graph.edges(keys=True):
        undirected.add_edge(u, v)

    if undirected.number_of_edges() == 0:
        assignments = {nid: 0 for nid in graph.nodes}
        communities = [
            {
                "id": 0,
                "label": _community_label(set(graph.nodes), graph),
                "size": graph.number_of_nodes(),
                "node_ids": list(graph.nodes),
                "programs": [
                    graph.nodes[n].get("label", n)
                    for n in graph.nodes
                    if graph.nodes[n].get("type") == "program"
                ],
            }
        ]
        return communities, assignments, 0.0

    try:
        partition = community.louvain_communities(undirected, seed=42, resolution=1.0)
        modularity = float(community.modularity(undirected, partition))
    except Exception:
        partition = list(community.greedy_modularity_communities(undirected))
        modularity = float(community.modularity(undirected, partition))

    communities: list[dict] = []
    assignments: dict[str, int] = {}
    for cid, members in enumerate(partition):
        member_set = set(members)
        for nid in member_set:
            assignments[nid] = cid
        communities.append(
            {
                "id": cid,
                "label": _community_label(member_set, graph),
                "size": len(member_set),
                "node_ids": sorted(member_set),
                "programs": sorted(
                    graph.nodes[n].get("label", n)
                    for n in member_set
                    if graph.nodes[n].get("type") == "program"
                ),
            }
        )

    communities.sort(key=lambda c: -c["size"])
    return communities, assignments, round(modularity, 4)


def enrich_graph_response(resp: GraphResponse, kg) -> GraphResponse:
    s = get_settings()
    try:
        communities, assignments, modularity = compute_communities(kg, resp)
    except Exception:
        communities, assignments, modularity = [], {}, 0.0
    labels = {c["id"]: c["label"] for c in communities}

    nodes: list[GraphNode] = []
    semantic_cache: dict[str, dict] = {}
    for node in resp.nodes:
        cid = assignments.get(node.id, 0)
        props = dict(node.properties)
        props["community_id"] = cid
        props["community_label"] = labels.get(cid, f"Cluster {cid}")
        if node.type == "variable":
            try:
                label = (node.label or "").upper()
                if label not in semantic_cache:
                    _, breakdown, qml_applied, _ = resolve_with_confidence(label, context=None, collapsed=False)
                    if qml_applied:
                        semantic_cache[label] = {"status": "qml", "confidence": breakdown.combined_confidence}
                    elif breakdown.ambiguity_score >= s.ambiguity_score_threshold:
                        semantic_cache[label] = {"status": "ambiguous", "confidence": breakdown.combined_confidence}
                    elif breakdown.combined_confidence >= 0.8:
                        semantic_cache[label] = {"status": "high", "confidence": breakdown.combined_confidence}
                    elif breakdown.combined_confidence >= 0.6:
                        semantic_cache[label] = {"status": "medium", "confidence": breakdown.combined_confidence}
                    else:
                        semantic_cache[label] = {"status": "ambiguous", "confidence": breakdown.combined_confidence}
                props["semantic_status"] = semantic_cache[label]["status"]
                props["semantic_confidence"] = semantic_cache[label]["confidence"]
            except Exception:
                props["semantic_status"] = "unknown"
        nodes.append(
            GraphNode(
                id=node.id,
                label=node.label,
                type=node.type,
                properties=props,
            )
        )

    stats = dict(resp.stats)
    stats["communities"] = communities
    stats["community_count"] = len(communities)
    stats["modularity"] = modularity

    return GraphResponse(nodes=nodes, edges=resp.edges, stats=stats)
