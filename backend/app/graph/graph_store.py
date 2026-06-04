"""Graph store factory — Neo4j primary, NetworkX fallback."""

from __future__ import annotations

from app.config import get_settings
from app.graph.knowledge_graph import KnowledgeGraph
from app.graph.neo4j_graph import Neo4jKnowledgeGraph

_store = None


def get_graph_store():
    global _store
    if _store is not None:
        return _store

    settings = get_settings()
    if settings.use_neo4j:
        neo = Neo4jKnowledgeGraph()
        if neo.connect():
            _store = neo
            return _store

    if settings.allow_offline_fallback:
        _store = KnowledgeGraph(load_persisted=False)
        return _store

    neo = Neo4jKnowledgeGraph()
    neo.connect()
    _store = neo
    return _store


def reset_graph_store() -> None:
    global _store
    _store = None