from typing import Tuple, List, Dict, Any
from assistant_api.reasoning.phase8.schemas import ResponsePackage, UILayout

def check_phase8_readiness(
    grounded_context: dict,
    reasoning_package: dict
) -> Tuple[bool, str]:
    """
    Validates that Phase 8 has sufficient input to proceed.
    Checks grounded_context readiness and presence of findings in reasoning_package.
    """
    if not grounded_context:
        return False, "Grounded context is empty or missing."
        
    ready_for_reasoning = grounded_context.get("ready_for_reasoning", False)
    if not ready_for_reasoning:
        # Check if there are data gaps
        gaps = grounded_context.get("data_gaps", [])
        gaps_str = f" Data gaps: {', '.join(gaps)}" if gaps else ""
        return False, f"Grounded context reports not ready for reasoning.{gaps_str}"
        
    if not reasoning_package:
        return False, "Reasoning package is empty or missing."
        
    answer = reasoning_package.get("answer", {})
    findings = answer.get("findings", [])
    if not findings:
        return False, "No findings detected in the reasoning package."
        
    return True, "Ready"

def get_degraded_fallback(
    reason: str,
    user_query: str
) -> ResponsePackage:
    """
    Constructs a low-confidence fallback ResponsePackage when readiness checks fail.
    """
    fallback_answer = (
        f"Unable to perform complete industrial reasoning: {reason}\n\n"
        "Please check the data availability or refine your query. "
        "The system context might be missing necessary sensor readings, alarm sequences, "
        "or maintenance records for this asset."
    )
    
    return ResponsePackage(
        answer=fallback_answer,
        citations=[],
        reasoning_summary="Readiness check failed, returned fallback response.",
        confidence=0.1,  # Low confidence
        recommendations=[
            {"recommendation_id": "REC-FB-001", "statement": "Verify device connection"},
            {"recommendation_id": "REC-FB-002", "statement": "Check data availability in historian"}
        ],
        follow_up_questions=[],
        visualizations=UILayout(layout_type="single", panels=[]),
        phase8_trace=[{
            "step": "readiness_gate",
            "status": "failed",
            "reason": reason
        }]
    )
