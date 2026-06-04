"""Neo4j knowledge graph store."""

from __future__ import annotations

import logging
from typing import Any

import networkx as nx

from app.config import get_settings
from app.models.schemas import GraphEdge, GraphNode, GraphResponse
from app.parser.cobol_parser import CobolEntity, CobolRelation, ParseResult

logger = logging.getLogger(__name__)


class Neo4jKnowledgeGraph:
    def __init__(self) -> None:
        self._driver = None
        self._connected = False
        self._fallback = nx.MultiDiGraph()

    def connect(self) -> bool:
        settings = get_settings()
        if not settings.use_neo4j:
            return False
        try:
            from neo4j import GraphDatabase

            self._driver = GraphDatabase.driver(
                settings.neo4j_uri,
                auth=(settings.neo4j_user, settings.neo4j_password),
            )
            self._driver.verify_connectivity()
            self._ensure_constraints()
            self._connected = True
            return True
        except Exception as e:
            logger.warning("Neo4j unavailable: %s", e)
            self._connected = False
            return False

    @property
    def connected(self) -> bool:
        return self._connected

    def _ensure_constraints(self) -> None:
        with self._driver.session() as session:
            session.run(
                "CREATE CONSTRAINT entity_id IF NOT EXISTS FOR (e:Entity) REQUIRE e.id IS UNIQUE"
            )

    def _run(self, query: str, **params: Any) -> list[dict]:
        with self._driver.session() as session:
            result = session.run(query, **params)
            return [r.data() for r in result]

    def clear(self) -> None:
        if self._connected:
            self._run("MATCH (n) DETACH DELETE n")
        self._fallback.clear()

    def ingest(self, result: ParseResult) -> None:
        for entity in result.entities:
            self.add_entity(entity)
        for rel in result.relations:
            self.add_relation(rel)

    def add_entity(self, entity: CobolEntity) -> None:
        if entity.id in self._fallback:
            data = self._fallback.nodes[entity.id]
            files = set(data.get("source_files", []))
            if entity.source_file:
                files.add(entity.source_file)
            for f in entity.properties.get("source_files", []):
                files.add(f)
            self._fallback.nodes[entity.id]["source_files"] = sorted(files)
        else:
            props = dict(entity.properties)
            if entity.source_file:
                props.setdefault("source_files", [entity.source_file])
            self._fallback.add_node(
                entity.id,
                label=entity.name,
                type=entity.type,
                source_file=entity.source_file,
                **props,
            )
        if not self._connected:
            return
        props = {
            "id": entity.id,
            "name": entity.name,
            "type": entity.type,
            "source_file": entity.source_file,
            **entity.properties,
        }
        self._run(
            "MERGE (e:Entity {id: $id}) SET e += $props",
            id=entity.id,
            props=props,
        )

    def add_relation(self, rel: CobolRelation) -> None:
        key = f"{rel.source}|{rel.relation}|{rel.target}"
        if rel.source in self._fallback and rel.target in self._fallback:
            self._fallback.add_edge(rel.source, rel.target, key=key, relation=rel.relation)
        if not self._connected:
            return
        import re

        rel_type = re.sub(r"[^A-Z0-9_]", "_", rel.relation.upper()) or "RELATED"
        self._run(
            f"""
            MATCH (a:Entity {{id: $source}}), (b:Entity {{id: $target}})
            MERGE (a)-[r:{rel_type} {{relation: $relation}}]->(b)
            """,
            source=rel.source,
            target=rel.target,
            relation=rel.relation,
        )

    def to_response(self) -> GraphResponse:
        if self._connected:
            nodes_raw = self._run(
                "MATCH (e:Entity) RETURN e.id AS id, e.name AS label, e.type AS type, "
                "e.source_file AS source_file"
            )
            edges_raw = self._run(
                "MATCH (a:Entity)-[r]->(b:Entity) "
                "RETURN a.id AS source, b.id AS target, type(r) AS relation, elementId(r) AS rid"
            )
            nodes = [
                GraphNode(
                    id=n["id"],
                    label=n.get("label") or n["id"],
                    type=n.get("type") or "unknown",
                    properties={"source_file": n.get("source_file") or ""},
                )
                for n in nodes_raw
            ]
            edges = [
                GraphEdge(
                    id=str(e.get("rid", i)),
                    source=e["source"],
                    target=e["target"],
                    relation=(e.get("relation") or "RELATED").lower(),
                )
                for i, e in enumerate(edges_raw)
            ]
        else:
            nodes = []
            for nid, data in self._fallback.nodes(data=True):
                nodes.append(
                    GraphNode(
                        id=nid,
                        label=data.get("label", nid),
                        type=data.get("type", "unknown"),
                        properties={k: v for k, v in data.items() if k not in ("label", "type")},
                    )
                )
            edges = []
            for u, v, key, data in self._fallback.edges(keys=True, data=True):
                edges.append(
                    GraphEdge(id=str(key), source=u, target=v, relation=data.get("relation", "related"))
                )

        stats = {
            "nodes": len(nodes),
            "edges": len(edges),
            "programs": sum(1 for n in nodes if n.type == "program"),
            "variables": sum(1 for n in nodes if n.type == "variable"),
            "store": "neo4j" if self._connected else "networkx-fallback",
        }
        return GraphResponse(nodes=nodes, edges=edges, stats=stats)

    @property
    def graph(self) -> nx.MultiDiGraph:
        """Compatibility for reasoning module using networkx."""
        if not self._fallback.nodes():
            g = nx.MultiDiGraph()
            resp = self.to_response()
            for n in resp.nodes:
                g.add_node(n.id, label=n.label, type=n.type, **n.properties)
            for e in resp.edges:
                g.add_edge(e.source, e.target, key=e.id, relation=e.relation)
            return g
        return self._fallback

    def find_by_name(self, name: str) -> list[str]:
        name_upper = name.upper()
        if self._connected:
            rows = self._run(
                "MATCH (e:Entity) WHERE toUpper(e.name) = $name RETURN e.id AS id",
                name=name_upper,
            )
            return [r["id"] for r in rows]
        return [
            nid
            for nid, d in self._fallback.nodes(data=True)
            if d.get("label", "").upper() == name_upper
        ]

    def downstream_impact(self, node_id: str) -> list[str]:
        g = self.graph
        affected: set[str] = set()
        if node_id not in g:
            return []
        for target in nx.descendants(g, node_id):
            data = g.nodes.get(target, {})
            if data.get("type") == "program":
                affected.add(data.get("label", target))
        return sorted(affected)

    def programs_using_entity(self, name: str) -> list[str]:
        g = self.graph
        programs: set[str] = set()
        for nid in self.find_by_name(name):
            for pred in g.predecessors(nid):
                data = g.nodes.get(pred, {})
                if data.get("type") == "program":
                    programs.add(data.get("label", pred))
        return sorted(programs)

    def list_variables(self) -> list[dict]:
        g = self.graph
        out = []
        for nid, data in g.nodes(data=True):
            if data.get("type") != "variable":
                continue
            out.append(
                {
                    "id": nid,
                    "name": data.get("label", nid),
                    "source_file": data.get("source_file", ""),
                    "connections": g.degree(nid),
                }
            )
        return sorted(out, key=lambda v: -v["connections"])

    def most_connected_variable(self) -> str | None:
        vars_ = self.list_variables()
        return vars_[0]["name"] if vars_ else None

    def save(self) -> None:
        pass

    def get_conditions_for_variable(self, variable_name: str) -> list[str]:
        if self._connected:
            rows = self._run(
                """
                MATCH (v:Entity {type: 'variable'})-[:HAS_CONDITION]->(c:Entity {type: 'condition_name'})
                WHERE toUpper(v.name) = $var_name
                RETURN c.name AS name
                """,
                var_name=variable_name.upper(),
            )
            return sorted(list(set(row["name"] for row in rows if row.get("name"))))
        
        g = self.graph
        nids = self.find_by_name(variable_name)
        var_nids = [nid for nid in nids if g.nodes[nid].get("type") == "variable"]
        if not var_nids:
            return []
        
        conditions = []
        for var_nid in var_nids:
            for _, target, data in g.out_edges(var_nid, data=True):
                if data.get("relation") == "has_condition":
                    tdata = g.nodes.get(target, {})
                    if tdata.get("type") == "condition_name":
                        conditions.append(tdata.get("label", target))
        return sorted(list(set(conditions)))
