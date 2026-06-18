from typing import Annotated, Any, Dict, List, Optional
from typing_extensions import TypedDict
import operator

def merge_dicts(left: dict, right: dict) -> dict:
    """Combines dictionaries across parallel nodes safely."""
    if left is None:
        left = {}
    if right is None:
        right = {}
    return {**left, **right}

class AssistantState(TypedDict):
    # Dynamic parameters from Pre-Orchestration
    primary_intent: Optional[str]
    visualization_intent: Optional[str]
    resolved_entities: Optional[dict]
    execution_plan: Optional[List[dict]]  # e.g., [{"agent": "alarm_agent", "inputs": {...}}]
    reasoning_mode: Optional[str]         # e.g., "RCA", "RETRIEVAL_ONLY", "FILTER_AND_COUNT"
    
    # State tracking with dictionary merge reducers
    agent_results: Annotated[Optional[dict], merge_dicts]      # Keyed by agent name (e.g., "alarm_agent")
    execution_status: Annotated[Optional[dict], merge_dicts]   # Keyed by agent name (e.g. {"alarm_agent": "success"})
    errors: Annotated[Optional[list], operator.add]            # Appended execution/warning messages
    node_execution_trace: Annotated[Optional[list], operator.add]  # Node execution logs
    
    # Session context
    token: Optional[str]
    conversation_id: Optional[str]

    # --- Standardized Output Packages (Preserve through LangGraph State) ---
    response_package: Optional[dict]
    reasoning_package: Optional[dict]
    grounded_context: Optional[dict]
    normalized_context: Optional[dict]
    evidence_package: Optional[dict]
    alarm_evidence: Optional[dict]
    trend_evidence: Optional[dict]
    document_evidence: Optional[dict]
    failure_evidence: Optional[dict]
    asset_evidence: Optional[dict]
    maintenance_evidence: Optional[dict]
    asset_ids: Optional[List[str]]
    source_refs: Optional[List[str]]
    execution_summary: Optional[dict]
    
    # Phase 9 output delivery fields
    validation_status: Optional[str]        # "success", "partial_success", "error"
    delivery_payload: Optional[dict]
    audit_log: Optional[dict]
    warnings: Annotated[Optional[list], operator.add]


