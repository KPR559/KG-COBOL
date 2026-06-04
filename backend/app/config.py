"""Application configuration — stack from PLAN (Neo4j, Milvus, Kafka, HF, QML)."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "COBOL Semantic Knowledge Graph"
    environment: str = "development"

    # Neo4j
    neo4j_uri: str = "bolt://localhost:7687"
    neo4j_user: str = "neo4j"
    neo4j_password: str = "cobol-kg-password"
    use_neo4j: bool = True

    # Milvus
    milvus_host: str = "localhost"
    milvus_port: int = 19530
    milvus_collection: str = "cobol_entity_embeddings"
    use_milvus: bool = True

    # Kafka
    kafka_bootstrap: str = "localhost:9092"
    kafka_ingest_topic: str = "cobol.ingest.events"
    use_kafka: bool = True

    # Hugging Face — primary: all-MiniLM-L6-v2 (384d); enterprise alt: all-mpnet-base-v2 (768d)
    hf_model_name: str = "/app/models/all-MiniLM-L6-v2"
    hf_device: str = "cpu"

    # QML (PennyLane + optional Qiskit Aer)
    use_qml: bool = True
    qml_device: str = "default.qubit"
    qiskit_enabled: bool = True
    qml_params_path: str = ""
    qml_pca_path: str = ""
    qml_labels_path: str = ""
    qml_pca_components: int = 8
    qml_entangle_layers: int = 2
    qml_max_qubits: int = 4
    qml_train_steps: int = 60
    qml_auto_train_on_ingest: bool = True

    # Hybrid confidence engine (embedding + graph + context)
    confidence_weight_embedding: float = 0.45
    confidence_weight_graph: float = 0.30
    confidence_weight_context: float = 0.25
    confidence_threshold: float = 0.68
    ambiguity_score_threshold: float = 0.52
    qml_extreme_ambiguity_override: float = 0.90
    semantic_competition_margin: float = 0.10
    graph_neighbor_hops: int = 1

    # Legacy aliases (mapped in ambiguity module if needed)
    semantic_ambiguity_margin: float = 0.10
    semantic_ambiguity_entropy: float = 0.75

    # Parsers
    parser_prefer_tree_sitter: bool = True
    parser_prefer_antlr: bool = True
    tree_sitter_grammar_path: str = ""

    # OpenRewrite
    openrewrite_cli: str = ""
    openrewrite_enabled: bool = True

    allow_offline_fallback: bool = True


@lru_cache
def get_settings() -> Settings:
    return Settings()
