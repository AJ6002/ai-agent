from typing import List
from assistant_api.reasoning.phase8.schemas import SynthesisStrategy, FollowUpQuestion

def generate_follow_ups(
    strategy: SynthesisStrategy,
    grounded_context: dict
) -> List[FollowUpQuestion]:
    """
    Follow-Up Generator — deterministic rule-based suggestions.
    Maps intent/strategy and entities to relevant, clickable follow-up questions.
    """
    follow_ups: List[FollowUpQuestion] = []
    
    metadata = grounded_context.get("context_metadata", {})
    target_assets = metadata.get("target_assets", [])
    asset_id = target_assets[0] if target_assets else None
    
    if strategy == SynthesisStrategy.RCA_SYNTHESIS:
        if asset_id:
            follow_ups.append(FollowUpQuestion(
                question=f"What is the maintenance history of @{asset_id}?",
                intent_hint="MAINTENANCE_QUERY"
            ))
            follow_ups.append(FollowUpQuestion(
                question=f"Show active alarms for @{asset_id} this week",
                intent_hint="ALARM_QUERY"
            ))
        else:
            follow_ups.append(FollowUpQuestion(
                question="Show active alarms across the unit",
                intent_hint="ALARM_QUERY"
            ))
            
    elif strategy == SynthesisStrategy.COMPLIANCE_SYNTHESIS:
        # Check if there are any failures
        evidence = grounded_context.get("evidence", [])
        has_failures = any(e.get("evidence_type") == "failure_mode" for e in evidence)
        
        if asset_id:
            follow_ups.append(FollowUpQuestion(
                question=f"Show compliance status report for @{asset_id}",
                intent_hint="REPORT_QUERY"
            ))
            if has_failures:
                follow_ups.append(FollowUpQuestion(
                    question=f"What are the failure modes associated with @{asset_id}?",
                    intent_hint="FAILURE_MODE_ANALYSIS"
                ))
        else:
            follow_ups.append(FollowUpQuestion(
                question="Which units are currently out of compliance?",
                intent_hint="ASSET_COMPLIANCE_QUERY"
            ))
            
    elif strategy == SynthesisStrategy.TREND_SYNTHESIS:
        if asset_id:
            follow_ups.append(FollowUpQuestion(
                question=f"Compare @{asset_id} current telemetry against last month's baseline",
                intent_hint="TREND_QUERY"
            ))
            follow_ups.append(FollowUpQuestion(
                question=f"Are there any alarms correlated with temperature spikes on @{asset_id}?",
                intent_hint="DIAGNOSTIC_RCA"
            ))
        else:
            follow_ups.append(FollowUpQuestion(
                question="Compare temperature trends across all unit compressors",
                intent_hint="TREND_QUERY"
            ))
            
    elif strategy == SynthesisStrategy.AGGREGATION_SYNTHESIS:
        follow_ups.append(FollowUpQuestion(
            question="List the specific assets that failed this week",
            intent_hint="ASSET_SEARCH"
        ))
        
    # Default fallbacks
    if len(follow_ups) < 3:
        if asset_id and not any(f.question.startswith(f"What is the status of @{asset_id}") for f in follow_ups):
            follow_ups.append(FollowUpQuestion(
                question=f"What is the status of @{asset_id}?",
                intent_hint="ASSET_DETAILS"
            ))
        if not any(f.intent_hint == "DOCUMENT_QUERY" for f in follow_ups):
            follow_ups.append(FollowUpQuestion(
                question="Search operations manual for compressor trip procedures",
                intent_hint="DOCUMENT_QUERY"
            ))
            
    return follow_ups[:3]
