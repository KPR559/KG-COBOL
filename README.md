# Quantum-Inspired COBOL Knowledge Graph

Production stack per project PLAN:

| Layer | Tech |
|-------|------|
| Parsing | **Tree-sitter**, **ANTLR 4**, OpenRewrite (optional) |
| Graph | **Neo4j** |
| Vectors | **Milvus** |
| Events | **Apache Kafka** |
| AI/ML | **Hugging Face Transformers**, **PyTorch** |
| QML | **PennyLane**, **Qiskit** |
| Infra | **Docker**, **Kubernetes**, **AWS** |

See [Documents/TECH_STACK.md](Documents/TECH_STACK.md) and [Documents/API.md](Documents/API.md).

## Quick start (full stack)

```bash
docker compose up -d
```

- **UI:** http://localhost:5173  
- **API:** http://localhost:8000/docs  
- **Semantic Report (PDF):** http://localhost:8000/api/reports/semantic-analysis  
- **Neo4j:** http://localhost:7474 (neo4j / cobol-kg-password)

Upload your COBOL — workspace starts empty; no demo auto-load.

### OpenRewrite (offline Maven cache)

If ingest reports `openrewrite_probe` errors, prefetch dependencies on the host then rebuild:

```powershell
cd backend
python tools/openrewrite/prefetch_m2.py
docker compose build backend
docker compose up -d backend
```

See [backend/tools/openrewrite/README.md](backend/tools/openrewrite/README.md).

## Local dev (API only, infra in Docker)

```bash
docker compose up -d neo4j milvus kafka
cd backend
cp .env.example .env
pip install -r requirements.txt
uvicorn main:app --reload --port 8000
```

```bash
cd frontend && npm install && npm run dev
```

## Generate ANTLR parser (optional local)

```bash
pip install antlr4-tools
cd backend
antlr4 -Dlanguage=Python3 -o grammars/generated grammars/Cobol.g4
```

## AWS / Kubernetes

- `k8s/` — manifests  
- `aws/README.md` — EKS, ECR, MSK, Neo4j Aura
