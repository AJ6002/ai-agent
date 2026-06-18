import logging
from typing import Dict, Any
from assistant_api.reasoning.schemas import StrategySelection

logger = logging.getLogger("advait_reasoning_strategy_selector")

def select_strategy(primary_intent: str) -> StrategySelection:
    """
    Step 2: Strategy Selector
    Maps intent to reasoning strategy and prompt template.
    """
    intent = (primary_intent or "UNKNOWN").upper()
    
    # Mapping intent to strategy and template
    if intent in ["DIAGNOSTIC_RCA", "RCA"]:
        return StrategySelection(
            strategy="RootCauseStrategy",
            template="rca.txt"
        )
    elif intent in ["ALARM_QUERY", "ALARM_EXPLANATION"]:
        return StrategySelection(
            strategy="AlarmExplanationStrategy",
            template="alarm_analysis.txt"
        )
    elif intent in ["TREND_QUERY", "TREND_ANALYSIS"]:
        return StrategySelection(
            strategy="TrendAnalysisStrategy",
            template="trend_analysis.txt"
        )
    elif intent in ["DOCUMENT_QUERY", "DOCUMENT_QA"]:
        return StrategySelection(
            strategy="DocumentQAStrategy",
            template="document_qa.txt"
        )
    elif intent in ["ASSET_DETAILS", "ASSET_SUMMARY"]:
        return StrategySelection(
            strategy="AssetSummaryStrategy",
            template="asset_summary.txt"
        )
    elif intent in ["ASSET_COMPLIANCE_QUERY", "COMPLIANCE_SUMMARY"]:
        return StrategySelection(
            strategy="ComplianceSummaryStrategy",
            template="document_qa.txt"
        )
    elif intent in ["AGGREGATION_QUERY", "AGGREGATION_SUMMARY"]:
        return StrategySelection(
            strategy="AggregationSummaryStrategy",
            template="asset_summary.txt"
        )
    else:
        logger.warning(f"Unknown intent: {primary_intent}. Falling back to GenericSummaryStrategy.")
        return StrategySelection(
            strategy="GenericSummaryStrategy",
            template="asset_summary.txt"
        )
