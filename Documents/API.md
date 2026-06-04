# API Reference — COBOL Semantic Knowledge Graph

Base URL: `http://127.0.0.1:8000`  
OpenAPI: `/docs`

**Rule:** Semantics and reasoning use **only your ingested workspace**. Upload with `replace=true` (default) to analyze a clean corpus.

---

## 1. Workspace (run these first)

| Method | Path | Purpose |
|--------|------|---------|
| `GET` | `/api/workspace/status` | Files, graph stats, corpus, stack connectivity |
| `POST` | `/api/workspace/clear` | Wipe graph, sources, corpus, embeddings |
| `POST` | `/api/ingest/upload?replace=true` | Upload **one** `.cob` / `.cpy` file |
| `POST` | `/api/ingest/batch?replace=true` | Upload **multiple** files |

---

## 2. Knowledge graph

| Method | Path | Purpose |
|--------|------|---------|
| `GET` | `/api/graph` | Nodes, edges, stats, **Louvain communities** |
| `GET` | `/api/entities` | All entities; `?type=program\|variable\|copybook\|file\|table` |
| `GET` | `/api/entities/variables` | Variables with connection counts |
| `GET` | `/api/entities/{name}/neighbors` | Adjacent nodes and relations |

Each graph node includes `properties.community_id` and `properties.community_label`.  
`stats.communities` lists clusters; `stats.modularity` is the Louvain modularity score.

---

## 3. Semantic layer

| Method | Path | Purpose |
|--------|------|---------|
| `GET` | `/api/semantic/{field_name}` | Meaning superposition |
| `POST` | `/api/semantic/resolve` | Context collapse |
| `GET` | `/api/context-presets/{field_name}` | IF/MOVE presets from source |
| `GET` | `/api/search?q=...&top_k=5` | Embedding similarity search |

---

## 4. Reasoning

| Method | Path | Purpose |
|--------|------|---------|
| `POST` | `/api/impact` | Impact analysis |
| `GET` | `/api/reasoning` | Rules, duplicates, modernization |

---

## 5. Operations

| Method | Path | Purpose |
|--------|------|---------|
| `GET` | `/health` | Liveness (`{"status":"ok"}`) |
| `GET` | `/` | API info |

---

## Typical flow

```
1. POST /api/ingest/batch?replace=true
2. GET  /api/workspace/status
3. GET  /api/graph
4. GET  /api/reasoning
5. GET  /api/semantic/{field}
6. POST /api/semantic/resolve
7. POST /api/impact
```
