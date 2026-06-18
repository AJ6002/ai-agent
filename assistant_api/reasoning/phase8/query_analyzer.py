from typing import List
from assistant_api.reasoning.phase8.schemas import SynthesisStrategy

def analyze_query(
    primary_intent: str,
    secondary_intents: List[str],
    reasoning_mode: str
) -> SynthesisStrategy:
    """
    Classifies the query and maps it to a specific synthesis strategy.
    Determines how evidence correlation and answer synthesis should proceed.
    """
    if len(secondary_intents) >= 2:
        return SynthesisStrategy.MULTI_INTENT_SYNTHESIS
        
    if primary_intent == "DIAGNOSTIC_RCA" or reasoning_mode == "RCA":
        return SynthesisStrategy.RCA_SYNTHESIS
        
    if primary_intent == "ASSET_COMPLIANCE_QUERY":
        return SynthesisStrategy.COMPLIANCE_SYNTHESIS
        
    if primary_intent == "AGGREGATION_QUERY" or reasoning_mode == "FILTER_AND_COUNT":
        return SynthesisStrategy.AGGREGATION_SYNTHESIS
        
    if primary_intent == "TREND_QUERY":
        return SynthesisStrategy.TREND_SYNTHESIS
        
    return SynthesisStrategy.DEFAULT_SYNTHESIS
