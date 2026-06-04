"""
End-to-end analysis flow (parse → graph → AI → reasoning → optional modernization).

1. Parse     — Tree-sitter / ANTLR (+ regex enrich), Kafka ingest events
2. Graph     — Neo4j knowledge graph
3. AI index  — Hugging Face embeddings → Milvus
4. Reasoning — impact, hidden rules, duplicates (graph + source)
5. QML       — embedding-similarity classifier when superposition is ambiguous
6. Modernize — OpenRewrite dry-run probe when CLI available
"""

from __future__ import annotations

import logging
import tempfile
from pathlib import Path

from app.config import get_settings
from app.ml.huggingface_embeddings import embed_mode, embed_text

logger = logging.getLogger(__name__)


def warmup_ai_embeddings() -> str:
    """Load HF model (or fallback) so first user query is fast."""
    embed_text("warmup")
    return embed_mode()


def run_openrewrite_probe(sources: dict[str, str]) -> dict | None:
    settings = get_settings()
    if not settings.openrewrite_enabled or not sources:
        return None

    from app.modernization.openrewrite_client import available, run_recipe

    if not available():
        return {"ok": False, "skipped": True, "reason": "OpenRewrite (Maven) not available"}

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for name, content in sources.items():
            (root / name).write_text(content, encoding="utf-8")
        result = run_recipe(root, dry_run=True)
        if not result.get("ok"):
            from pathlib import Path as P

            cache_jar = P("/opt/openrewrite/m2-cache/org/openrewrite/maven/rewrite-maven-plugin/6.12.0/rewrite-maven-plugin-6.12.0.jar")
            if cache_jar.is_file():
                result["toolchain_ready"] = True
                result["hint"] = "Re-run: python backend/tools/openrewrite/prefetch_m2.py then rebuild backend"
        return result


def warmup_qml_backend() -> str:
    """Prime PennyLane/Qiskit device so stack status reports actual backend."""
    from app.ml.qml_semantic import qml_backend_name, quantum_similarity_classify
    from app.semantic.embeddings import embed_entity, embed_meaning

    settings = get_settings()
    if settings.use_qml:
        entity = embed_entity("WS-AMT", "variable")
        meanings = [
            embed_meaning("monetary amount", "financial"),
            embed_meaning("status code", "identifier"),
            embed_meaning("date field", "temporal"),
        ]
        quantum_similarity_classify(entity, meanings, context_strength=0.1)
    return qml_backend_name()


def train_qml_semantic_params() -> dict | None:
    """Train or load QML PCA + entangling classifier from corpus (and optional labels)."""
    settings = get_settings()
    if not settings.use_qml:
        return None
    try:
        from app.ml.qml_train import ensure_trained_params
        from app.ml.qml_evaluation import evaluate_qml_classifier

        params = ensure_trained_params()
        w = params["entangle_weights"]
        eval_report = evaluate_qml_classifier(use_qml=True)
        return {
            "trained": True,
            "pca_components": settings.qml_pca_components,
            "entangle_layers": settings.qml_entangle_layers,
            "entangle_weights_shape": list(w.shape),
            "labeled_eval": eval_report,
        }
    except Exception as e:
        logger.warning("QML parameter training skipped: %s", e)
        return {"trained": False, "error": str(e)}


def post_ingest_stack(sources: dict[str, str]) -> dict:
    """Run stack hooks after corpus is loaded (AI warmup + QML + OpenRewrite probe)."""
    return {
        "hf_embed_mode": warmup_ai_embeddings(),
        "qml_params": train_qml_semantic_params(),
        "qml_backend": warmup_qml_backend(),
        "openrewrite_probe": run_openrewrite_probe(sources),
    }
