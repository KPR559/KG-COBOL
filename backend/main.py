"""Quantum-Inspired COBOL Knowledge Graph API — production workspace model."""

from __future__ import annotations

from typing import Optional
from io import BytesIO

from fastapi import FastAPI, File, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.graph.community_detection import enrich_graph_response
from app.services.reporting import generate_semantic_analysis_report_pdf
from app.models.schemas import GraphResponse, ImpactRequest, SemanticState
from app.semantic.context_resolver import resolve_from_code_context
from app.semantic.embeddings import similar_entities
from app.semantic.quantum_semantic import collapse_state, get_superposition
from app.services.pipeline import (
    get_all_entities,
    get_context_presets,
    get_entity_neighbors,
    get_graph,
    get_impact,
    get_reasoning_reports,
    get_variables,
)
from app.services.dashboard_summary import build_dashboard_summary
from app.services.workspace import (
    clear_workspace,
    ingest_files,
    workspace_status,
)

app = FastAPI(
    title="COBOL Semantic Knowledge Graph API",
    description="Real-time COBOL knowledge graph — semantics derived only from your ingested corpus.",
    version="2.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class ContextRequest(BaseModel):
    field_name: str
    context: dict = Field(default_factory=dict)
    program_lines: list[str] = Field(default_factory=list)


@app.get("/api/workspace/status")
def api_workspace_status():
    """Files loaded, graph stats, corpus tokens, and stack connectivity."""
    return workspace_status()


@app.get("/api/dashboard/summary")
def api_dashboard_summary():
    """Executive metrics: semantic intelligence, QML impact, risk, redundancy."""
    return build_dashboard_summary()


@app.post("/api/workspace/clear")
def api_workspace_clear():
    """Clear graph, source files, corpus, and embeddings."""
    return clear_workspace()


@app.post("/api/ingest/upload")
async def api_ingest_upload(
    file: UploadFile = File(...),
    replace: bool = True,
    run_stack_probe: bool = True,
):
    """Upload one COBOL/copybook file. replace=true clears previous workspace."""
    content = (await file.read()).decode("utf-8", errors="replace")
    return ingest_files(
        [(file.filename or "upload.cob", content)],
        replace=replace,
        run_stack_probe=run_stack_probe,
    )


@app.post("/api/ingest/batch")
async def api_ingest_batch(
    files: list[UploadFile] = File(...),
    replace: bool = True,
    run_stack_probe: bool = True,
):
    """Upload multiple COBOL artifacts as a new analysis workspace."""
    batch: list[tuple[str, str]] = []
    for f in files:
        content = (await f.read()).decode("utf-8", errors="replace")
        batch.append((f.filename or "upload.cob", content))
    return ingest_files(batch, replace=replace, run_stack_probe=run_stack_probe)


@app.get("/api/graph", response_model=GraphResponse)
def api_graph():
    kg = get_graph()
    return enrich_graph_response(kg.to_response(), kg)


@app.get("/api/entities")
def api_entities(type: Optional[str] = None):
    """List entities; optional filter: program, variable, copybook, file, table, section."""
    return {"entities": get_all_entities(type)}


@app.get("/api/entities/variables")
def api_variables():
    return {"variables": get_variables()}


@app.get("/api/entities/{entity_name}/neighbors")
def api_neighbors(entity_name: str):
    return get_entity_neighbors(entity_name)


@app.get("/api/semantic/{field_name}", response_model=SemanticState)
def api_semantic(field_name: str):
    return get_superposition(field_name)


@app.post("/api/semantic/resolve", response_model=SemanticState)
def api_semantic_resolve(req: ContextRequest):
    if req.program_lines:
        return resolve_from_code_context(req.field_name, req.program_lines, req.context)
    return collapse_state(req.field_name, req.context)


@app.get("/api/context-presets/{field_name}")
def api_context_presets(field_name: str):
    return {"field": field_name.upper(), "presets": get_context_presets(field_name)}


@app.get("/api/search")
def api_search(q: str, top_k: int = 5):
    return {"query": q, "results": similar_entities(q, top_k)}


@app.post("/api/impact")
def api_impact(req: ImpactRequest):
    return get_impact(req.entity_name, req.context)


@app.get("/api/reasoning")
def api_reasoning():
    return get_reasoning_reports()

@app.get("/api/reports/semantic-analysis")
def api_semantic_analysis_report():
    """Download a PDF summary of the current COBOL semantic knowledge graph analysis."""
    pdf_bytes = generate_semantic_analysis_report_pdf()
    headers = {"Content-Disposition": "attachment; filename=semantic_analysis_report.pdf"}
    return StreamingResponse(BytesIO(pdf_bytes), media_type="application/pdf", headers=headers)

@app.get("/")
def root():
    return {
        "message": "COBOL Semantic Knowledge Graph API",
        "version": "2.0.0",
        "docs": "/docs",
        "workspace": "/api/workspace/status",
    }


@app.get("/health")
def health():
    return {"status": "ok"}

