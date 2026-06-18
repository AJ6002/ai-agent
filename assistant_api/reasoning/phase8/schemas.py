from typing import List, Optional, Dict, Any
from pydantic import BaseModel
from enum import Enum

class SynthesisStrategy(str, Enum):
    RCA_SYNTHESIS = "RCA_SYNTHESIS"
    COMPLIANCE_SYNTHESIS = "COMPLIANCE_SYNTHESIS"
    AGGREGATION_SYNTHESIS = "AGGREGATION_SYNTHESIS"
    TREND_SYNTHESIS = "TREND_SYNTHESIS"
    MULTI_INTENT_SYNTHESIS = "MULTI_INTENT_SYNTHESIS"
    DEFAULT_SYNTHESIS = "DEFAULT_SYNTHESIS"

class Citation(BaseModel):
    citation_id: str          # e.g. "CIT-001"
    statement: str            # The claim being cited
    evidence_ids: List[str]   # Linked evidence from grounded_context
    source_agent: str         # e.g. "alarm_agent"
    confidence: float

class FollowUpQuestion(BaseModel):
    question: str
    intent_hint: str          # suggested primary_intent for this follow-up

class ChartSpec(BaseModel):
    chart_type: str              # e.g. "line_chart" | "bar_chart" | "heatmap" | "kpi_card" | "status_table"
    title: str
    x_axis: Optional[str] = None
    y_axis: Optional[str] = None
    series: Optional[List[str]] = None
    data_source_agent: str
    data_key: str
    aggregation: Optional[str] = None
    color_scheme: str = "industrial_blue"

class ChartPanel(BaseModel):
    position: str                 # "primary" | "secondary" | "sidebar"
    chart_spec: ChartSpec
    weight: float                 # relative width/height 0.0–1.0
    options: Optional[List[Dict[str, Any]]] = None

class UILayout(BaseModel):
    layout_type: str              # "single" | "grid_2" | "grid_3" | "split"
    panels: List[ChartPanel]      # ordered list of panels

class ResponsePackage(BaseModel):
    answer: str               # Final synthesized answer (markdown)
    citations: List[Citation]
    reasoning_summary: str    # One-line summary of reasoning chain
    confidence: float         # Composite: context_confidence × reasoning_confidence
    recommendations: List[Dict[str, Any]]
    follow_up_questions: List[FollowUpQuestion]
    visualizations: UILayout
    phase8_trace: List[Dict[str, Any]]  # Step-by-step execution log

# Evidence correlation schemas
class EvidenceNode(BaseModel):
    evidence_id: str
    source_agent: str
    timestamp: Optional[str] = None
    asset_id: Optional[str] = None
    content: Dict[str, Any]

class CorrelationEdge(BaseModel):
    source_id: str
    target_id: str
    correlation_type: str      # "temporal" | "asset" | "causal"
    weight: float

class EvidenceCluster(BaseModel):
    cluster_id: str
    evidence_ids: List[str]
    reason: str

class CorrelatedEvidenceGraph(BaseModel):
    nodes: List[EvidenceNode]
    edges: List[CorrelationEdge]
    clusters: List[EvidenceCluster]
    correlation_score: float

# Visualization sub-pipeline schemas
class DataShape(BaseModel):
    task_type: str
    data_shape: str
    asset_count: int
    kpi_count: int
    time_series_present: bool
    alarm_count: int
    has_comparison_axis: bool

class RuleEngineResult(BaseModel):
    candidates: List[str]
    scores: Dict[str, float]
    winner: Optional[str] = None
    score_gap: float
    rule_engine_confidence: float

class CandidateVisual(BaseModel):
    chart_type: str
    score: float
    data_source_agent: str
    data_key: str
    axes: Dict[str, str]
    aggregation: Optional[str] = None
    requires_multi_series: bool
