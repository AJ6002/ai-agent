from typing import List, Dict, Any
from assistant_api.reasoning.phase8.schemas import (
    ResponsePackage,
    Citation,
    FollowUpQuestion,
    UILayout
)

def assemble_response(
    answer: str,
    citations: List[Citation],
    confidence: float,
    recommendations: List[Dict[str, Any]],
    follow_ups: List[FollowUpQuestion],
    visualizations: UILayout,
    reasoning_summary: str,
    phase8_trace: List[Dict[str, Any]]
) -> dict:
    """
    Response Assembler.
    Assembles all Phase 8 components into the final structured ResponsePackage dict.
    """
    pkg = ResponsePackage(
        answer=answer,
        citations=citations,
        reasoning_summary=reasoning_summary,
        confidence=confidence,
        recommendations=recommendations,
        follow_up_questions=follow_ups,
        visualizations=visualizations,
        phase8_trace=phase8_trace
    )
    return pkg.model_dump()
