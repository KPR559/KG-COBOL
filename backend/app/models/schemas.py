from pydantic import BaseModel, Field


class SemanticMeaning(BaseModel):
    label: str
    probability: float = Field(ge=0.0, le=1.0)
    category: str = ""


class ConfidenceBreakdown(BaseModel):
    embedding_similarity: float = 0.0
    graph_similarity: float = 0.0
    context_similarity: float = 0.0
    level88_similarity: float = 0.0
    level88_evidence_count: int = 0
    combined_confidence: float = 0.0
    ambiguity_score: float = 0.0
    meaning_entropy: float = 0.0
    top_probability_gap: float = 0.0
    qml_recommended: bool = False
    qml_reason: str = ""
    weights: dict[str, float] = Field(default_factory=dict)


class SemanticState(BaseModel):
    entity_id: str
    entity_name: str
    meanings: list[SemanticMeaning]
    dominant: str | None = None
    collapsed: bool = False
    ambiguous: bool = False
    qml_applied: bool = False
    confidence: float | None = None
    confidence_breakdown: ConfidenceBreakdown | None = None
    pre_qml_meanings: list[SemanticMeaning] = Field(default_factory=list)
    post_qml_meanings: list[SemanticMeaning] = Field(default_factory=list)
    confidence_before_qml: float | None = None
    confidence_after_qml: float | None = None
    confidence_gain: float | None = None
    level88_conditions: list[str] = Field(default_factory=list)
    level88_boosts: dict[str, float] = Field(default_factory=dict)


class GraphNode(BaseModel):
    id: str
    label: str
    type: str
    properties: dict = Field(default_factory=dict)


class GraphEdge(BaseModel):
    id: str
    source: str
    target: str
    relation: str


class GraphResponse(BaseModel):
    nodes: list[GraphNode]
    edges: list[GraphEdge]
    stats: dict = Field(default_factory=dict)


class ImpactRequest(BaseModel):
    entity_name: str
    context: dict = Field(default_factory=dict)


class ImpactResult(BaseModel):
    entity: str
    affected_programs: list[str]
    affected_systems: list[str]
    semantic_state: SemanticState | None = None
    reasoning: list[str] = Field(default_factory=list)


class AnalyzeResponse(BaseModel):
    programs_parsed: int
    entities_extracted: int
    relationships: int
    graph: GraphResponse
    sample_semantic: SemanticState | None = None
