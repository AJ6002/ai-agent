import logging
from typing import Dict, Any, Optional
from assistant_api.reasoning.schemas import ContextInterpreterConfigs

logger = logging.getLogger("advait_reasoning_context_interpreter")

def interpret_context(
    grounded_context: Dict[str, Any],
    primary_intent: str
) -> ContextInterpreterConfigs:
    """
    Step 1: Context Interpreter
    Determines reasoning mode, allowed outputs, depth, and constraints.
    """
    # 1. Determine reasoning mode based on primary intent
    if primary_intent in ["DIAGNOSTIC_RCA", "RCA"]:
        reasoning_mode = "RCA"
    elif primary_intent in ["ASSET_COMPLIANCE_QUERY", "FAILURE_MODE_ANALYSIS"]:
        reasoning_mode = "Compliance Analysis"
    elif primary_intent in ["ALARM_QUERY", "ALARM_EXPLANATION"]:
        reasoning_mode = "Alarm Query"
    elif primary_intent in ["DOCUMENT_QUERY", "DOCUMENT_QA"]:
        reasoning_mode = "Document QA"
    elif primary_intent == "MAINTENANCE_QUERY":
        reasoning_mode = "Maintenance Summary"
    elif primary_intent == "TREND_QUERY":
        reasoning_mode = "Trend Summary"
    elif primary_intent == "REPORT_QUERY":
        reasoning_mode = "Report Summary"
    elif primary_intent in ["AGGREGATION_QUERY", "ASSET_DISCOVERY", "ASSET_DETAILS",
                            "ASSET_SEARCH", "ASSET_COMPARISON", "ASSET_HIERARCHY"]:
        reasoning_mode = "Retrieval"
    else:
        reasoning_mode = "Retrieval"

    # 2. Establish baseline rules based on reasoning mode
    max_findings = 5
    evidence_budget = 20

    # Analytical modes — full reasoning enabled
    if reasoning_mode == "RCA":
        allow_recommendations = True
        allow_hypotheses = True
    elif reasoning_mode == "Compliance Analysis":
        allow_recommendations = True
        allow_hypotheses = False
    elif reasoning_mode == "Alarm Query":
        allow_recommendations = True
        allow_hypotheses = False
    elif reasoning_mode == "Document QA":
        allow_recommendations = False
        allow_hypotheses = True
    else:
        # All retrieval/summary modes — no analytical outputs
        allow_recommendations = False
        allow_hypotheses = False

    # 3. Apply edge cases
    # Low Context Confidence: confidence < 0.5 -> allow_hypotheses=False
    confidence = grounded_context.get("confidence", 1.0)
    if confidence < 0.5:
        logger.warning(f"Low context confidence ({confidence} < 0.5). Disabling hypotheses.")
        allow_hypotheses = False

    # Unresolved Conflicts — log them but do NOT penalise finding budget.
    # Conflicts are signals of analytical complexity; the LLM should reason
    # about them as explicit CONF-XXX evidence, not be given fewer slots.
    conflicts = grounded_context.get("conflicts_detected", [])
    if conflicts:
        logger.info(
            f"{len(conflicts)} conflict(s) detected in grounded context. "
            f"They will be injected as CONF-XXX evidence items for the LLM to cite."
        )

    return ContextInterpreterConfigs(
        reasoning_mode=reasoning_mode,
        allow_recommendations=allow_recommendations,
        allow_hypotheses=allow_hypotheses,
        max_findings=max_findings,
        evidence_budget=evidence_budget
    )
