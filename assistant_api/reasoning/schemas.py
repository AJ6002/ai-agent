from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field

FindingType = Literal["observation", "inference", "hypothesis"]

class Finding(BaseModel):
    finding_id: str
    statement: str
    finding_type: FindingType
    evidence_ids: List[str] = Field(default_factory=list)

class Recommendation(BaseModel):
    recommendation_id: str
    statement: str
    basis_finding_ids: List[str] = Field(default_factory=list)

class ContextInterpreterConfigs(BaseModel):
    reasoning_mode: str
    allow_recommendations: bool
    allow_hypotheses: bool
    max_findings: int
    evidence_budget: int

class StrategySelection(BaseModel):
    strategy: str
    template: str

class ReasoningAnswer(BaseModel):
    summary: str
    reasoning_mode: str
    findings: List[Finding] = Field(default_factory=list)
    recommendations: List[Recommendation] = Field(default_factory=list)
    limitations: List[str] = Field(default_factory=list)
    unresolved_conflicts: List[Dict[str, Any]] = Field(default_factory=list)
    context_confidence: float
    reasoning_confidence: float
    visualization_type: Optional[str] = "NONE"

class ReasoningTraceItem(BaseModel):
    step: str
    status: str
    duration_ms: float

class ReasoningDebug(BaseModel):
    prompt: str
    raw_llm_output: Any
    verified_claims: List[Finding] = Field(default_factory=list)

class ReasoningOutputPackage(BaseModel):
    answer: ReasoningAnswer
    reasoning_trace: List[ReasoningTraceItem] = Field(default_factory=list)
    debug: ReasoningDebug

