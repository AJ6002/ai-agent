from pydantic import BaseModel, Field
from typing import List, Dict, Any, Optional

# --- Agent Metadata Schema ---

class AgentExecutionResult(BaseModel):
    agent: str
    success: bool
    execution_time_ms: float
    source_count: int
    data: Dict[str, Any]
    errors: List[str] = Field(default_factory=list)

# --- Concrete Evidence Schemas ---

class AssetEvidence(BaseModel):
    assets: List[Dict[str, Any]] = Field(default_factory=list)
    metadata: Dict[str, Any] = Field(default_factory=dict)

class AlarmItem(BaseModel):
    timestamp: str
    description: str
    severity: str
    asset_id: Optional[str] = None
    # Source references for Phase 6 citation grounding
    source_id: Optional[str] = None
    source_type: Optional[str] = None
    retrieved_at: Optional[str] = None

class AlarmEvidence(BaseModel):
    alarms: List[AlarmItem] = Field(default_factory=list)
    scope: Optional[str] = None

class TrendStats(BaseModel):
    max: float
    min: float
    avg: float
    unit: str
    asset_id: Optional[str] = None
    # Raw time-series for chart rendering
    timestamps: Optional[List[str]] = None
    values: Optional[List[float]] = None
    # Source references for Phase 6 citation grounding
    source_id: Optional[str] = None
    source_type: Optional[str] = None
    retrieved_at: Optional[str] = None

class TrendEvidence(BaseModel):
    trends: Dict[str, TrendStats] = Field(default_factory=dict)

class DocumentItem(BaseModel):
    text: str
    source: str
    page: int
    asset_id: Optional[str] = None
    # Multi-asset document attribution (avoids fake single-asset tagging)
    asset_ids: Optional[List[str]] = None
    # Source references for Phase 6 citation grounding
    source_id: Optional[str] = None
    source_type: Optional[str] = None
    retrieved_at: Optional[str] = None

class DocumentEvidence(BaseModel):
    documents: List[DocumentItem] = Field(default_factory=list)

class FailureItem(BaseModel):
    failure_id: str
    timestamp: str
    description: str
    component: Optional[str] = None
    maintenance_status: Optional[str] = None
    asset_id: Optional[str] = None
    # Source references for Phase 6 citation grounding
    source_id: Optional[str] = None
    source_type: Optional[str] = None
    retrieved_at: Optional[str] = None

class FailureEvidence(BaseModel):
    failures: List[FailureItem] = Field(default_factory=list)

class WorkOrderItem(BaseModel):
    wo_id: str
    asset_id: str
    type: str
    status: str
    description: Optional[str] = None
    priority: Optional[str] = None
    created_at: Optional[str] = None
    completed_at: Optional[str] = None
    assigned_to: Optional[str] = None
    cost_usd: Optional[float] = None
    scheduled_date: Optional[str] = None
    overdue: Optional[bool] = None
    source_id: Optional[str] = None
    source_type: Optional[str] = None
    retrieved_at: Optional[str] = None

class MaintenanceEvidence(BaseModel):
    work_orders: List[WorkOrderItem] = Field(default_factory=list)

# --- Unified Output Schemas ---

class EvidencePackage(BaseModel):
    asset_evidence: Optional[AssetEvidence] = None
    alarm_evidence: Optional[AlarmEvidence] = None
    trend_evidence: Optional[TrendEvidence] = None
    document_evidence: Optional[DocumentEvidence] = None
    failure_evidence: Optional[FailureEvidence] = None
    maintenance_evidence: Optional[MaintenanceEvidence] = None

class ExecutionSummary(BaseModel):
    successful_agents: List[str]
    failed_agents: List[str]
    warnings: List[str] = Field(default_factory=list)

class OrchestratorResponse(BaseModel):
    asset_evidence: Optional[AssetEvidence] = None
    alarm_evidence: Optional[AlarmEvidence] = None
    trend_evidence: Optional[TrendEvidence] = None
    document_evidence: Optional[DocumentEvidence] = None
    failure_evidence: Optional[FailureEvidence] = None
    maintenance_evidence: Optional[MaintenanceEvidence] = None
    source_refs: List[str] = Field(default_factory=list)
    execution_summary: ExecutionSummary
