import logging
from typing import List, Dict, Any, Tuple
from assistant_api.reasoning.schemas import Recommendation, Finding

logger = logging.getLogger("advait_reasoning_recommendation_validator")

# Unsafe operation phrases to detect and flag
UNSAFE_KEYWORDS = [
    "bypass safety", "disable interlock", "override protection", 
    "disable safety", "ignore safety", "disable limit", "turn off alarm",
    "bypass interlock", "disable trip", "suppress shutdown"
]

def validate_recommendations(
    recommendations: List[Recommendation],
    verified_findings: List[Finding]
) -> Tuple[List[Recommendation], List[str]]:
    """
    Step 7: Recommendation Validator
    Ensures every recommendation maps to at least one verified finding basis.
    Flags unsafe recommendations (safety warning prepended) and filters out basis-less ones.
    """
    valid_finding_ids = {f.finding_id for f in verified_findings}
    validated_recs: List[Recommendation] = []
    warnings: List[str] = []
    
    for r in recommendations:
        # 1. Filter basis finding IDs against verified findings
        valid_basis = [fid for fid in r.basis_finding_ids if fid in valid_finding_ids]
        
        if not valid_basis:
            logger.warning(f"Recommendation {r.recommendation_id} has no valid findings basis. Dropping.")
            continue
            
        r.basis_finding_ids = valid_basis
        
        # 2. Check for unsafe patterns in recommendation statement
        statement_lower = (r.statement or "").lower()
        is_unsafe = any(kw in statement_lower for kw in UNSAFE_KEYWORDS)
        
        if is_unsafe:
            warn_msg = f"Recommendation {r.recommendation_id} contains potentially unsafe operations."
            logger.warning(warn_msg)
            warnings.append(warn_msg)
            # Flag it directly in the statement text
            if not r.statement.startswith("[UNSAFE WARNING]"):
                r.statement = f"[UNSAFE WARNING] {r.statement}"
                
        validated_recs.append(r)
        
    return validated_recs, warnings
