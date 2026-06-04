"""Knowledge graph built on NetworkX with JSON persistence."""

from __future__ import annotations

import json
from pathlib import Path

import networkx as nx

from app.models.schemas import GraphEdge, GraphNode, GraphResponse
from app.parser.cobol_parser import CobolEntity, CobolRelation, ParseResult

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
GRAPH_FILE = DATA_DIR / "graph_store.json"


class KnowledgeGraph:
    def __init__(self, load_persisted: bool = False) -> None:
        self.graph = nx.MultiDiGraph()
        if load_persisted:
            self._load()

    def _load(self) -> None:
        if GRAPH_FILE.exists():
            with open(GRAPH_FILE, encoding="utf-8") as f:
                data = json.load(f)
            for node in data.get("nodes", []):
                self.graph.add_node(node["id"], **node)
            for edge in data.get("edges", []):
                self.graph.add_edge(
                    edge["source"],
                    edge["target"],
                    key=edge.get("id", f"{edge['source']}-{edge['target']}"),
                    relation=edge["relation"],
                )

    def save(self) -> None:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        nodes = [
            {"id": n, **{k: v for k, v in d.items() if k != "id"}}
            for n, d in self.graph.nodes(data=True)
        ]
        edges = []
        for u, v, key, data in self.graph.edges(keys=True, data=True):
            edges.append(
                {
                    "id": str(key),
                    "source": u,
                    "target": v,
                    "relation": data.get("relation", "related"),
                }
            )
        with open(GRAPH_FILE, "w", encoding="utf-8") as f:
            json.dump({"nodes": nodes, "edges": edges}, f, indent=2)

    def clear(self) -> None:
        self.graph.clear()

    def ingest(self, result: ParseResult) -> None:
        for entity in result.entities:
            self.add_entity(entity)
        for rel in result.relations:
            self.add_relation(rel)

    def add_entity(self, entity: CobolEntity) -> None:
        if entity.id in self.graph:
            data = self.graph.nodes[entity.id]
            files = set(data.get("source_files", []))
            if entity.source_file:
                files.add(entity.source_file)
            for f in entity.properties.get("source_files", []):
                files.add(f)
            self.graph.nodes[entity.id]["source_files"] = sorted(files)
            return
        props = dict(entity.properties)
        if entity.source_file:
            props.setdefault("source_files", [entity.source_file])
        self.graph.add_node(
            entity.id,
            label=entity.name,
            type=entity.type,
            source_file=entity.source_file,
            **props,
        )

    def add_relation(self, rel: CobolRelation) -> None:
        if rel.source not in self.graph:
            return
        if rel.target not in self.graph:
            return
        key = f"{rel.source}|{rel.relation}|{rel.target}"
        self.graph.add_edge(rel.source, rel.target, key=key, relation=rel.relation)

    def to_response(self) -> GraphResponse:
        nodes = []
        for nid, data in self.graph.nodes(data=True):
            nodes.append(
                GraphNode(
                    id=nid,
                    label=data.get("label", nid),
                    type=data.get("type", "unknown"),
                    properties={
                        k: v
                        for k, v in data.items()
                        if k not in ("label", "type")
                    },
                )
            )
        edges = []
        for u, v, key, data in self.graph.edges(keys=True, data=True):
            edges.append(
                GraphEdge(
                    id=str(key),
                    source=u,
                    target=v,
                    relation=data.get("relation", "related"),
                )
            )
        stats = {
            "nodes": self.graph.number_of_nodes(),
            "edges": self.graph.number_of_edges(),
            "programs": sum(1 for _, d in self.graph.nodes(data=True) if d.get("type") == "program"),
            "variables": sum(1 for _, d in self.graph.nodes(data=True) if d.get("type") == "variable"),
        }
        return GraphResponse(nodes=nodes, edges=edges, stats=stats)

    def find_by_name(self, name: str) -> list[str]:
        name_upper = name.upper()
        return [
            nid
            for nid, data in self.graph.nodes(data=True)
            if data.get("label", "").upper() == name_upper
        ]

    def downstream_impact(self, node_id: str) -> list[str]:
        affected: set[str] = set()
        for target in nx.descendants(self.graph, node_id):
            data = self.graph.nodes.get(target, {})
            if data.get("type") == "program":
                affected.add(data.get("label", target))
        # Also find programs that call into programs using this variable
        for _, target, data in self.graph.out_edges(node_id, data=True):
            tdata = self.graph.nodes.get(target, {})
            if tdata.get("type") == "program":
                affected.add(tdata.get("label", target))
            for desc in nx.descendants(self.graph, target):
                ddata = self.graph.nodes.get(desc, {})
                if ddata.get("type") == "program":
                    affected.add(ddata.get("label", desc))
        return sorted(affected)

    def programs_using_entity(self, name: str) -> list[str]:
        programs: set[str] = set()
        for nid in self.find_by_name(name):
            for pred in self.graph.predecessors(nid):
                data = self.graph.nodes.get(pred, {})
                if data.get("type") == "program":
                    programs.add(data.get("label", pred))
        return sorted(programs)

    def list_variables(self) -> list[dict]:
        """All variable nodes with connection counts."""
        vars_out: list[dict] = []
        for nid, data in self.graph.nodes(data=True):
            if data.get("type") != "variable":
                continue
            degree = self.graph.degree(nid)
            vars_out.append(
                {
                    "id": nid,
                    "name": data.get("label", nid),
                    "source_file": data.get("source_file", ""),
                    "connections": degree,
                }
            )
        return sorted(vars_out, key=lambda v: -v["connections"])

    def most_connected_variable(self) -> str | None:
        variables = self.list_variables()
        return variables[0]["name"] if variables else None

    def get_conditions_for_variable(self, variable_name: str) -> list[str]:
        nids = self.find_by_name(variable_name)
        var_nids = [nid for nid in nids if self.graph.nodes[nid].get("type") == "variable"]
        if not var_nids:
            return []
        
        conditions = []
        for var_nid in var_nids:
            for _, target, data in self.graph.out_edges(var_nid, data=True):
                if data.get("relation") == "has_condition":
                    tdata = self.graph.nodes.get(target, {})
                    if tdata.get("type") == "condition_name":
                        conditions.append(tdata.get("label", target))
        return sorted(list(set(conditions)))
