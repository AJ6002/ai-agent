import logging
from typing import List, Dict, Any

logger = logging.getLogger("advait_grounding_confidence_engine")

def calculate_confidence(
    source_refs: List[Dict[str, Any]],
    conflicts_detected: List[Dict[str, Any]],
    retrieval_errors: List[Dict[str, Any]]
) -> float:
    """
    Calculates overall package confidence score based on:
      - Conflicts detected (unresolved ones carry a 0.10 penalty)
      - Source completeness (partial: -0.15, missing: -0.30)
      - Connection/timeout errors (each logs a 0.20 penalty)
    
    Clamps result to [0.10, 1.00].
    """
    conflict_penalty = 0.0
    for conflict in conflicts_detected:
        if not conflict.get("resolved", False):
            conflict_penalty += 0.10
    conflict_penalty = min(conflict_penalty, 0.40)
    
    completeness_penalty = 0.0
    for src in source_refs:
        comp = src.get("completeness", "complete")
        if comp == "partial":
            completeness_penalty += 0.15
        elif comp == "missing":
            completeness_penalty += 0.30
            
    retrieval_error_penalty = 0.20 * len(retrieval_errors)
    retrieval_error_penalty = min(retrieval_error_penalty, 0.60)
    
    confidence = 1.0 - conflict_penalty - completeness_penalty - retrieval_error_penalty
    confidence = round(min(max(confidence, 0.10), 1.00), 2)
    
    logger.info(
        f"Confidence Engine: conflict_penalty={conflict_penalty} | "
        f"completeness_penalty={completeness_penalty} | "
        f"error_penalty={retrieval_error_penalty} | confidence={confidence}"
    )
    return confidence
