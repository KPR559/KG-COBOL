# Hybrid Semantic Confidence Architecture

Research-grade pipeline: **COBOL → Parser → Knowledge Graph → Embeddings → Confidence Engine → (optional) QML → Output**

---

## End-to-end flow

```mermaid
flowchart LR
    A[COBOL source] --> B[Parser facade]
    B --> C[Knowledge Graph]
    B --> D[Corpus index]
    C --> E[Entity embeddings]
    D --> E
    E --> F[Confidence Engine]
    C --> F
    D --> F
    F --> G{Route}
    G -->|confidence ≥ τ| H[Classical output]
    G -->|low confidence + ambiguous| I[PennyLane QML]
    I --> H
```

| Stage | Module | Output |
|-------|--------|--------|
| Parse | `parser_facade` | Entities, relations |
| Graph | `neo4j_graph` / `knowledge_graph` | Typed nodes & edges |
| Index | `embeddings.index_from_graph` | 384-d vectors in Milvus + memory |
| Meanings | `token_analyzer` + embedding reweight | Candidate meanings + probabilities |
| Confidence | `confidence_engine` | S_emb, S_graph, S_ctx, combined score |
| Ambiguity | `confidence_engine.compute_ambiguity_score` | Entropy + competition + embed overlap |
| QML | `qml_semantic` (PennyLane / Qiskit Aer) | Rebalanced probabilities |

---

## 1. Embedding model

### Recommended (current default)

| Model | Dimensions | Use case |
|-------|------------|----------|
| **`sentence-transformers/all-MiniLM-L6-v2`** | 384 | Production default — fast, good for identifiers & short text |

### Enterprise upgrade path

| Model | Dimensions | Use case |
|-------|------------|----------|
| **`sentence-transformers/all-mpnet-base-v2`** | 768 | Higher semantic fidelity, 2–3× slower |
| **Domain fine-tune** | 384/768 | Fine-tune on COBOL identifier + comment pairs from your corpus |

### Encoding templates (`embeddings.build_entity_text`)

| Entity type | Template intent |
|-------------|-----------------|
| `program` | PROGRAM-ID, procedure division |
| `variable` | Data item, PIC, working storage |
| `copybook` | COPY, shared definitions |
| `file` / `table` | I/O and persistence |
| `rule` | IF / MOVE / COMPUTE snippet |
| **Meaning** | `Semantic meaning category {cat}: {label}` |

Vectors are **L2-normalized implicitly** via cosine similarity; store in **Milvus** (COSINE) with in-memory fallback.

---

## 2. Graph similarity (S_graph)

For entity *e* with embedding **v_e**:

1. Resolve graph node IDs via `find_by_name(label)`.
2. Collect **1-hop** predecessors and successors (configurable: `GRAPH_NEIGHBOR_HOPS=1`).
3. For each neighbor *n* with vector **v_n** (indexed at ingest, or computed on demand):

   \[
   \text{raw} = \frac{1}{|N|} \sum_{n \in N} \cos(\mathbf{v}_e, \mathbf{v}_n)
   \]

4. Map to [0, 1]: \( S_{\text{graph}} = (\text{raw} + 1) / 2 \)

**Interpretation:** High S_graph means the entity is semantically aligned with its dependency neighborhood (programs it calls, variables it uses, copybooks it includes).

**Enterprise extensions:** 2-hop PPR, relation-type weights (`calls` > `contains`), Neo4j GDS node similarity.

---

## 3. Context similarity (S_ctx)

### With execution context (IF/MOVE presets, user context)

Build text: `COBOL execution context: FIELD1=value1; FIELD2=value2` → **v_ctx**

\[
S_{\text{ctx}} = 0.55 \cdot \frac{\cos(\mathbf{v}_e, \mathbf{v}_{ctx}) + 1}{2} + 0.45 \cdot \frac{\cos(\mathbf{v}_{ctx}, \mathbf{v}_{m^*}) + 1}{2}
\]

where **v_m*** is the embedding of the dominant meaning hypothesis.

### Without explicit context

Use **corpus co-occurrence density** for the field (from ingested source):

\[
S_{\text{ctx}} = \mathrm{clip}_{[0,1]}\big(0.45 + 0.35 \cdot \min(1, |C|/8) + 0.20 \cdot \min(1, \sum C / 20)\big)
\]

---

## 4. Embedding similarity (S_emb)

For meanings \(m_i\) with probability \(p_i\) and prototype embedding \(\mathbf{v}_{m_i}\):

\[
S_{\text{emb}} = \sum_i p_i \cdot \frac{\cos(\mathbf{v}_e, \mathbf{v}_{m_i}) + 1}{2}
\]

Meaning probabilities are first **reweighted** by embedding alignment (softmax over structural weights × alignment), then normalized.

---

## 5. Combined confidence (normalization)

Weights from config (must sum to 1 after normalization):

\[
\text{Confidence} = w_1 S_{\text{emb}} + w_2 S_{\text{graph}} + w_3 S_{\text{ctx}}
\]

**Production defaults:**

| Parameter | Default | Notes |
|-----------|---------|-------|
| `CONFIDENCE_WEIGHT_EMBEDDING` | 0.45 | Primary semantic signal |
| `CONFIDENCE_WEIGHT_GRAPH` | 0.30 | Structural validation |
| `CONFIDENCE_WEIGHT_CONTEXT` | 0.25 | Execution / co-occurrence |
| `CONFIDENCE_THRESHOLD` | **0.68** | Below → eligible for QML |

Confidence is **clipped to [0, 1]** — not a calibrated probability unless you add Platt scaling on a labeled validation set.

---

## 6. Ambiguity detection (replaces fixed margin-only heuristics)

\[
A = 0.40 \cdot H(p) + 0.35 \cdot (1 - \text{gap}) + 0.25 \cdot \cos(\mathbf{v}_{m_1}, \mathbf{v}_{m_2})
\]

| Term | Meaning |
|------|---------|
| \(H(p)\) | Normalized Shannon entropy of meaning distribution |
| gap | \((p_1 - p_2) / p_1\) — relative separation of top two meanings |
| \(\cos(\mathbf{v}_{m_1}, \mathbf{v}_{m_2})\) | Top two meaning prototypes close in embedding space |

**Ambiguous when** \(A \geq\) `AMBIGUITY_SCORE_THRESHOLD` (default **0.52**).

---

## 7. QML routing (selective, not per-entity)

QML runs **only if all** of:

1. `USE_QML=true`
2. At least **2** meaning hypotheses
3. **Confidence < CONFIDENCE_THRESHOLD** (0.68)
4. **Ambiguity score ≥ AMBIGUITY_SCORE_THRESHOLD** (0.52)
5. **Probability gap** \(p_1 - p_2 <\) `SEMANTIC_COMPETITION_MARGIN` (0.10)

Otherwise: classical normalized probabilities only.

### Simulator stack

| Priority | Backend | Config |
|----------|---------|--------|
| 1 | **Qiskit Aer** via `pennylane-qiskit` | `QISKIT_ENABLED=true` |
| 2 | PennyLane **`default.qubit`** | `QML_DEVICE=default.qubit` |
| 3 | Classical renorm | On circuit failure |

**Classifier pipeline:**

```
384-d HF embedding → PCA (8-d) → AmplitudeEmbedding → StronglyEntanglingLayers → qml.probs
```

- PCA is fit on corpus entity + meaning prototype vectors (`data/qml_pca.npz`).
- Entangling weights are trained (`data/qml_params.npz`); context scales layer weights.
- Classical fallback: softmax on cosine similarities (when QML unavailable).

**Training teachers (priority):**

1. Human/business labels — `data/qml_semantic_labels.json` (evaluation + training override)
2. Embedding-engine reweighted distribution (prototype fallback)

**Evaluation:** `python -m app.ml.qml_train --force --eval` or ingest hook `labeled_eval` in post-ingest stack.

**Known limitation:** With &gt;8 competing meanings, extend `QML_PCA_COMPONENTS` (qubits = ceil(log2(components))).

---

## 8. API surface

`SemanticState` now includes:

- `confidence` — combined score
- `confidence_breakdown` — S_emb, S_graph, S_ctx, ambiguity, entropy, gap, `qml_reason`

Business rules use `score_rule_confidence()` (embedding-based, not fixed 0.75).

---

## 9. Configuration reference

```env
# Confidence fusion
CONFIDENCE_WEIGHT_EMBEDDING=0.45
CONFIDENCE_WEIGHT_GRAPH=0.30
CONFIDENCE_WEIGHT_CONTEXT=0.25
CONFIDENCE_THRESHOLD=0.68
AMBIGUITY_SCORE_THRESHOLD=0.52
SEMANTIC_COMPETITION_MARGIN=0.10
GRAPH_NEIGHBOR_HOPS=1

# Embeddings
HF_MODEL_NAME=/app/models/all-MiniLM-L6-v2

# QML
USE_QML=true
QISKIT_ENABLED=true
QML_DEVICE=default.qubit
```

---

## 10. Enterprise tuning guide

| Symptom | Action |
|---------|--------|
| Too many QML calls | Raise `CONFIDENCE_THRESHOLD` to 0.72–0.75 |
| Missed ambiguous fields | Lower `AMBIGUITY_SCORE_THRESHOLD` to 0.48 |
| Ignoring graph structure | Raise `CONFIDENCE_WEIGHT_GRAPH` to 0.40 |
| Weak context use | Raise `CONFIDENCE_WEIGHT_CONTEXT`; ensure co-occurrence index runs on ingest |
| Slow inference | Keep MiniLM; batch embed at ingest; cache vectors |
| Need calibrated % | Collect labeled field meanings; fit isotonic regression on combined score |

---

## 11. Implementation files

| File | Role |
|------|------|
| `app/semantic/confidence_engine.py` | Core fusion, ambiguity, QML routing |
| `app/semantic/embeddings.py` | Type-aware encoding, Milvus, cosine |
| `app/semantic/quantum_semantic.py` | API-facing resolution |
| `app/semantic/ambiguity.py` | Entropy + QML similarity classification |
| `app/ml/qml_semantic.py` | PCA embedding classifier + entangling layers |
| `app/ml/qml_pca.py` | PCA fit/transform for QML features |
| `app/ml/qml_labels.py` | Human/business label file loader |
| `app/ml/qml_evaluation.py` | Labeled-pair accuracy / KL metrics |
| `data/qml_semantic_labels.json` | Optional ground-truth meaning distributions |
| `app/config.py` | Thresholds & weights |

This design replaces prototype heuristics with **measurable signals** grounded in embeddings and the knowledge graph, while keeping QML as a **rare, justified** resolver for genuinely uncertain semantics.
