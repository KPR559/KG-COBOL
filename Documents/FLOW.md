# Analysis flow — parse → AI → QML (on ambiguity)

This is the runtime pipeline after you upload COBOL.

```
┌─────────────┐    ┌──────────────┐    ┌─────────────────┐    ┌──────────────┐
│ 1. Parse    │───▶│ 2. Graph     │───▶│ 3. AI index     │───▶│ 4. Reasoning │
│ Tree-sitter │    │ Neo4j        │    │ HF → Milvus     │    │ rules/impact │
│ + ANTLR     │    │ Kafka events │    │ corpus tokens   │    │ duplicates   │
│ + regex     │    └──────────────┘    └────────┬────────┘    └──────────────┘
└─────────────┘                                 │
                                                ▼
                                    ┌───────────────────────┐
                                    │ 5. Semantic (on query)│
                                    │ AI token meanings     │
                                    │ IF ambiguous → QML    │
                                    │ (PennyLane collapse)  │
                                    └───────────────────────┘
                                                │
                                                ▼
                                    ┌───────────────────────┐
                                    │ 6. OpenRewrite probe    │
                                    │ (dry-run after ingest)  │
                                    └───────────────────────┘
```

## When QML runs

QML is **not** applied to every field. The **confidence engine** routes to PennyLane only when:

- Combined confidence &lt; `CONFIDENCE_THRESHOLD` (default **0.68**), and
- Ambiguity score ≥ `AMBIGUITY_SCORE_THRESHOLD` (default **0.52**), and
- Top-two meaning probabilities compete within `SEMANTIC_COMPETITION_MARGIN` (default **0.10**)

See [SEMANTIC_CONFIDENCE_ARCHITECTURE.md](SEMANTIC_CONFIDENCE_ARCHITECTURE.md) for formulas.

API fields on `SemanticState`:

- `ambiguous` — superposition detected
- `qml_applied` — QML embedding-similarity classifier was used

## Tool usage per step

| Step | Tools |
|------|--------|
| Parse | Tree-sitter (AST + regex), ANTLR (grammar + regex), Kafka ingest events |
| Graph | Neo4j |
| AI | Hugging Face `sentence-transformers/all-MiniLM-L6-v2`, PyTorch, Milvus |
| Semantic | Corpus token AI + PennyLane QML if ambiguous; optional Qiskit (`QISKIT_ENABLED=true`) |
| Post-ingest | OpenRewrite Maven plugin dry-run (`run-rewrite.sh`) |

Check live status: `GET /api/workspace/status` (includes stack connectivity).
