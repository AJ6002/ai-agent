import logging
from typing import List, Dict, Any

logger = logging.getLogger("advait_reasoning_confidence_engine")

def calculate_reasoning_confidence(
    context_confidence: float,
    supported_findings_count: int,
    unsupported_findings_count: int,
    conflicts_count: int
) -> float:
    """
    Step 8: Reasoning Confidence Engine
    Computes reasoning confidence score deterministically.
    Never lets the LLM generate this score.
    """
    # Initialize with the context confidence base
    confidence = context_confidence
    
    # 1. Apply penalty for unsupported findings that were rejected
    # Penalty: 0.05 per rejected finding
    unsupported_penalty = 0.05 * unsupported_findings_count
    
    # 2. Apply penalty for unresolved data conflicts
    # Penalty: 0.08 per conflict detected in grounded context
    conflict_penalty = 0.08 * conflicts_count
    
    # Calculate final score
    final_confidence = confidence - unsupported_penalty - conflict_penalty
    
    # Clamp the confidence score to [0.0, 1.0]
    final_confidence = max(0.0, min(1.0, round(final_confidence, 2)))
    
    logger.info(
        f"Confidence calculation details: "
        f"Context Confidence={context_confidence}, "
        f"Unsupported Penalty=-{unsupported_penalty} ({unsupported_findings_count} items), "
        f"Conflict Penalty=-{conflict_penalty} ({conflicts_count} items). "
        f"Final Reasoning Confidence={final_confidence}"
    )
    
    return final_confidence
