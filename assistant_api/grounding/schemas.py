from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field

# Enumerations for grounding metadata
EvidenceType = Literal["alarm", "trend", "document", "failure_mode", "incident", "report", "asset"]
EvidenceCategory = Literal["Observation", "Inference", "Reference"]
CompletenessStatus = Literal["complete", "partial", "missing"]
AssetScope = Literal["single_asset", "multi_asset", "unit", "plant", "site", "fleet"]

class SourceReference(BaseModel):
    """Represents a validated metadata link back to a datasource provider."""
    source_ref_id: str  # E.g., "SRC-ALARM-SERVICE", "SRC-HISTORIAN-API"
    label: str          # Friendly name
    source_type: Literal[
        "alarm_service", "historian_api", "doc_retrieval", 
        "failure_database", "maintenance_db", "asset_catalog"
    ]
    completeness: CompletenessStatus
    retrieved_at: str   # ISO8601 string
    details: Optional[str] = None

class EvidenceItem(BaseModel):
    """Standardized representation of a single retrieved fact or dataset."""
    evidence_id: str  # Stably derived, e.g. "ALM-90421", "DOC-CHUNK-123"
    evidence_type: EvidenceType
    category: EvidenceCategory
    asset_id: Optional[str] = None
    description: str
    value: Optional[Any] = None
    unit: Optional[str] = None
    timestamp: Optional[str] = None  # ISO8601
    source_ref_id: str        # Explicit linkage matching SourceReference.source_ref_id
    completeness: CompletenessStatus
    contribution_score: float = 0.0  # Rank score (0.0 to 1.0)
    provenance: Dict[str, Any] = Field(default_factory=dict)  # Trace: {"agent": "alarm_agent", ...}
    raw_payload: Dict[str, Any] = Field(default_factory=dict)  # Unmodified raw JSON retrieved from backend API

class ContextMetadata(BaseModel):
    """Metadata describing the query parameters and execution bounds."""
    intent: str
    time_scope: Dict[str, Any]  # E.g., {"from": "...", "to": "..."}
    scope: AssetScope
    target_assets: List[str]

class GroundedContextPackage(BaseModel):
    """The final structured grounded context output payload."""
    version: str = "1.0.0"
    context_metadata: ContextMetadata
    evidence: List[Dict[str, Any]] = Field(default_factory=list)  # List of EvidenceItem dicts, sorted by score desc
    grouped_evidence: Dict[str, List[Dict[str, Any]]] = Field(default_factory=dict)  # Evidence items grouped by asset_id
    source_refs: List[Dict[str, Any]] = Field(default_factory=list) # List of SourceReference dicts
    conflicts_detected: List[Dict[str, Any]] = Field(default_factory=list)
    data_gaps: List[str] = Field(default_factory=list)
    retrieval_completeness: float = 0.0  # (Complete Sources / Expected Sources)
    confidence: float = 0.0  # Package confidence score (0.0 to 1.0)
    ready_for_reasoning: bool = False
    retrieval_errors: List[Dict[str, Any]] = Field(default_factory=list)  # Track agent timeout/connection failures
    
    # Future-proofing schema support
    incident_evidence: Optional[List[Dict[str, Any]]] = Field(default_factory=list)
    work_order_evidence: Optional[List[Dict[str, Any]]] = Field(default_factory=list)
