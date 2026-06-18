import re
from typing import List
from assistant_api.reasoning.phase8.schemas import Citation

def calculate_composite_confidence(
    grounded_context_confidence: float,
    reasoning_confidence: float,
    citations: List[Citation],
    answer_text: str,
    evidence_correlation_score: float
) -> float:
    """
    Confidence Scorer — deterministic Python scoring engine.
    Calculates composite confidence based on grounding, reasoning,
    citation coverage, and evidence correlation.
    """
    # 1. Calculate citation coverage ratio
    # Split by punctuation + space to count sentences
    sentences = [s for s in re.split(r'(?<=[.!?])\s+', answer_text) if s.strip()]
    total_statements = len(sentences)
    
    if total_statements > 0:
        # Number of unique statements cited
        cited_statements_count = len({c.statement for c in citations})
        citation_coverage_ratio = min(1.0, cited_statements_count / total_statements)
    else:
        citation_coverage_ratio = 1.0
        
    # 2. Compute weighted average
    final_confidence = (
        grounded_context_confidence * 0.35
        + reasoning_confidence * 0.40
        + citation_coverage_ratio * 0.15
        + evidence_correlation_score * 0.10
    )
    
    # Ensure range [0.0, 1.0]
    return round(max(0.0, min(1.0, final_confidence)), 2)
