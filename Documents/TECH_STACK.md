# Tech Stack (mandatory components)

| Layer | Technology | Role in project |
|-------|------------|-----------------|
| **Parsing** | Tree-sitter | Primary AST / structure parse |
| | ANTLR 4 | Grammar-based COBOL parse (`grammars/Cobol.g4`) |
| | OpenRewrite | Optional modernization recipes (JVM CLI) |
| **Graph DB** | Neo4j | Knowledge graph persistence & Cypher queries |
| **Vector DB** | Milvus | Entity embeddings (Hugging Face vectors) |
| **Streaming** | Apache Kafka | Ingest & analysis events (`cobol.ingest.events`) |
| **AI / ML** | Hugging Face Transformers | Semantic embeddings |
| | PyTorch | Model runtime |
| **QML** | PennyLane | Quantum-inspired probability collapse |
| | Qiskit | Optional Aer backend (`pennylane-qiskit`) |
| **API** | FastAPI | REST backend |
| **Frontend** | React + Vite + ReactFlow | UI |
| **Infra** | Docker Compose | Local full stack |
| | Kubernetes | Production orchestration (`k8s/`) |
| | AWS (EKS, ECR, MSK, Aura) | Cloud deployment (`aws/README.md`) |

## Parser priority

1. Tree-sitter (if `tree-sitter-cobol` or grammar `.so` available)
2. ANTLR 4 (generated from `Cobol.g4` at Docker build)
3. Regex fallback (always available)

## Local run (full stack)

```bash
docker compose up -d
# API: http://localhost:8000/docs
# UI: http://localhost:5173
# Neo4j Browser: http://localhost:7474
```

## Environment

Copy `backend/.env.example` → `backend/.env` and adjust hosts for Docker vs local.
