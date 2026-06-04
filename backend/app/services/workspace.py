"""Workspace — Neo4j + Milvus + Kafka + Tree-sitter/ANTLR parsing."""

from __future__ import annotations

from datetime import datetime, timezone

from app.graph.graph_store import get_graph_store, reset_graph_store
from app.infrastructure.kafka_events import ingest_completed, ingest_file_parsed, ingest_started, semantic_indexed
from app.infrastructure.milvus_store import get_milvus
from app.models.schemas import AnalyzeResponse, SemanticState
from app.parser.parser_facade import parse_file
from app.semantic.code_context import index_cooccurrence_from_corpus
from app.semantic.corpus_vocabulary import build_corpus_from_sources, get_corpus, reset_corpus
from app.semantic.embeddings import clear_embeddings, index_from_graph
from app.semantic.quantum_semantic import get_superposition
from app.config import get_settings
from app.parser.parser_facade import parser_status
from app.infrastructure.kafka_events import kafka_connected
from app.ml.qml_semantic import qml_backend_name
from app.modernization.openrewrite_client import available as openrewrite_available
from app.ml.huggingface_embeddings import embed_mode

_source_files: dict[str, str] = {}
_workspace_meta: dict = {
    "file_count": 0,
    "last_ingest": None,
    "status": "empty",
    "parsers_used": [],
}


def get_graph():
    return get_graph_store()


def get_source_files() -> dict[str, str]:
    return dict(_source_files)


def workspace_status() -> dict:
    kg = get_graph()
    resp = kg.to_response()
    settings = get_settings()
    milvus = get_milvus()

    return {
        "status": _workspace_meta["status"],
        "file_count": _workspace_meta["file_count"],
        "files": sorted(_source_files.keys()),
        "last_ingest": _workspace_meta["last_ingest"],
        "graph_stats": resp.stats,
        "corpus_tokens": sorted(get_corpus().tokens),
        "corpus_identifiers_count": len(get_corpus().identifiers),
        "parsers_used": _workspace_meta.get("parsers_used", []),
        "stack": {
            "neo4j": getattr(kg, "connected", False),
            "milvus": milvus.connected,
            "kafka": kafka_connected() if settings.use_kafka else False,
            "qml": settings.use_qml,
            "qml_backend": qml_backend_name(),
            "qiskit": settings.qiskit_enabled,
            "hf_model": settings.hf_model_name,
            "hf_embed_mode": embed_mode(),
            "parsers": parser_status(),
            "openrewrite_available": openrewrite_available(),
            "openrewrite_probe": (_workspace_meta.get("stack_run") or {}).get("openrewrite_probe"),
        },
    }


def _rebuild_semantic_index() -> None:
    kg = get_graph()
    ids = [d.get("label", "") for _, d in kg.graph.nodes(data=True) if d.get("label")]
    build_corpus_from_sources(_source_files, ids)
    index_cooccurrence_from_corpus(_source_files)
    clear_embeddings()
    count = index_from_graph(kg)
    semantic_indexed(count)


def clear_workspace() -> dict:
    global _source_files, _workspace_meta
    kg = get_graph()
    kg.clear()
    if hasattr(kg, "save"):
        kg.save()
    _source_files.clear()
    reset_corpus()
    clear_embeddings()
    milvus = get_milvus()
    if milvus.connected:
        milvus.clear()
    _workspace_meta = {"file_count": 0, "last_ingest": None, "status": "empty", "parsers_used": []}
    reset_graph_store()
    return workspace_status()


def _ingest_parsed(filename: str, content: str) -> tuple[int, int, str]:
    kg = get_graph()
    _source_files[filename] = content
    result, parser_name = parse_file(content, filename)
    kg.ingest(result)
    ingest_file_parsed(filename, len(result.entities), len(result.relations), parser_name)
    return len(result.entities), len(result.relations), parser_name


def ingest_files(
    files: list[tuple[str, str]],
    replace: bool = False,
    run_stack_probe: bool = True,
) -> AnalyzeResponse:
    global _workspace_meta

    if replace:
        clear_workspace()

    if not files:
        return AnalyzeResponse(
            programs_parsed=0,
            entities_extracted=0,
            relationships=0,
            graph=get_graph().to_response(),
        )

    ingest_started(len(files))
    total_entities = 0
    total_rels = 0
    parsers: list[str] = []

    for filename, content in files:
        e, r, p = _ingest_parsed(filename, content)
        total_entities += e
        total_rels += r
        parsers.append(p)

    kg = get_graph()
    if hasattr(kg, "save"):
        kg.save()
    _rebuild_semantic_index()

    _workspace_meta["file_count"] = len(_source_files)
    _workspace_meta["last_ingest"] = datetime.now(timezone.utc).isoformat()
    _workspace_meta["status"] = "ready"
    _workspace_meta["parsers_used"] = parsers

    stats = kg.to_response().stats
    ingest_completed(dict(stats))

    if run_stack_probe:
        from app.services.analysis_flow import post_ingest_stack

        _workspace_meta["stack_run"] = post_ingest_stack(_source_files)
    else:
        _workspace_meta["stack_run"] = {}

    sample_semantic: SemanticState | None = None
    hub = kg.most_connected_variable()
    if hub:
        sample_semantic = get_superposition(hub)

    return AnalyzeResponse(
        programs_parsed=stats.get("programs", 0),
        entities_extracted=total_entities,
        relationships=total_rels,
        graph=kg.to_response(),
        sample_semantic=sample_semantic,
    )