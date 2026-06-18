import logging
from typing import List, Dict, Any, Tuple
from assistant_api.grounding.schemas import ContextMetadata

logger = logging.getLogger("advait_grounding_context_builder")

def evaluate_readiness_and_metadata(
    evidence_items: List[Dict[str, Any]],
    intent: str,
    time_scope: Dict[str, Any],
    scope: str,
    target_assets: List[str]
) -> Tuple[bool, List[str], Dict[str, Any], Dict[str, List[Dict[str, Any]]]]:
    """
    Evaluates intent-based readiness rules, flags missing evidence,
    constructs ContextMetadata, and groups evidence by asset_id.
    
    Returns:
        A tuple of (ready_for_reasoning, data_gaps, context_metadata_dict, grouped_evidence)
    """
    data_gaps = []
    ready_for_reasoning = True

    # Count evidence types
    evidence_types = {x.get("evidence_type") for x in evidence_items}
    
    # 1. Evaluate Readiness Rules by Intent
    intent_norm = intent.upper() if intent else "UNKNOWN"
    
    if intent_norm == "DIAGNOSTIC_RCA":
        if "alarm" not in evidence_types and "trend" not in evidence_types:
            ready_for_reasoning = False
            data_gaps.append("Missing both alarm history and trend telemetry required for RCA.")
            
    elif intent_norm == "ALARM_QUERY":
        if "alarm" not in evidence_types:
            ready_for_reasoning = False
            data_gaps.append("Missing alarm history evidence.")
            
    elif intent_norm == "TREND_QUERY":
        if "trend" not in evidence_types:
            ready_for_reasoning = False
            data_gaps.append("Missing historian trend telemetry.")
            
    elif intent_norm == "DOCUMENT_QUERY":
        if "document" not in evidence_types:
            ready_for_reasoning = False
            data_gaps.append("Missing matching document chunks.")
            
    elif intent_norm == "REPORT_QUERY":
        if "document" not in evidence_types and "report" not in evidence_types:
            ready_for_reasoning = False
            data_gaps.append("Missing reports or document references.")
            
    elif intent_norm in ["ASSET_DETAILS", "ASSET_HIERARCHY", "ASSET_SEARCH", "ASSET_DISCOVERY"]:
        if "asset" not in evidence_types:
            ready_for_reasoning = False
            data_gaps.append("Missing asset status catalog definition.")
            
    elif intent_norm == "MAINTENANCE_QUERY":
        if "report" not in evidence_types:
            ready_for_reasoning = False
            data_gaps.append("Missing work order maintenance history.")
            
    elif intent_norm in ["ASSET_COMPLIANCE_QUERY", "COMPLIANCE_QUERY"]:
        if not {"failure_mode", "incident", "document"}.intersection(evidence_types):
            ready_for_reasoning = False
            data_gaps.append("Missing compliance documentation, incident reports, or failure mode references.")
            
    elif intent_norm == "ASSET_COMPARISON":
        # Group items by asset_id to count distinct assets retrieved
        distinct_assets = {x.get("asset_id") for x in evidence_items if x.get("asset_id")}
        if len(distinct_assets) < 2:
            ready_for_reasoning = False
            data_gaps.append(f"Insufficient assets for comparison. Expected >= 2, found {len(distinct_assets)}: {distinct_assets}")
            
    elif intent_norm == "AGGREGATION_QUERY":
        if "trend" not in evidence_types and "alarm" not in evidence_types:
            ready_for_reasoning = False
            data_gaps.append("Missing trend or alarm dataset to aggregate.")

    # 2. Build Context Metadata
    # Normalize scope to match the AssetScope literal constraints
    scope_norm = str(scope).lower()
    if scope_norm in ["asset", "single_asset"]:
        scope_norm = "single_asset" if len(target_assets) <= 1 else "multi_asset"
    elif scope_norm not in ["single_asset", "multi_asset", "unit", "plant", "site", "fleet"]:
        scope_norm = "single_asset"

    context_metadata = ContextMetadata(
        intent=intent,
        time_scope=time_scope,
        scope=scope_norm,
        target_assets=target_assets
    )

    # 3. Group Evidence by Asset ID
    grouped_evidence = {}
    for item in evidence_items:
        aid = item.get("asset_id") or "UNSPECIFIED"
        grouped_evidence.setdefault(aid, []).append(item)

    return ready_for_reasoning, data_gaps, context_metadata.model_dump(), grouped_evidence
