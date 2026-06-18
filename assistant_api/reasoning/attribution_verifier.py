import logging
from typing import Dict, Any, List, Tuple
from assistant_api.reasoning.schemas import Finding

logger = logging.getLogger("advait_reasoning_attribution_verifier")

def verify_finding_attribution(
    finding: Finding,
    evidence_pool: List[Dict[str, Any]],
    allow_hypotheses: bool = True
) -> Tuple[bool, List[str], str]:
    """
    Verifies if a single finding is supported by the evidence pool based on its type.
    Returns: (supported_bool, valid_evidence_ids, action_status)
    action_status can be: "keep", "downgrade", "reject"
    """
    # Create lookup map for easy evidence validation
    evidence_map = {e.get("evidence_id"): e for e in evidence_pool if e.get("evidence_id")}
    
    # Filter out referenced IDs that are not present in the evidence context pool
    valid_ids = [eid for eid in finding.evidence_ids if eid in evidence_map]
    
    matching_ev_items = [evidence_map[eid] for eid in valid_ids]
    
    if finding.finding_type == "observation":
        # Observation requires strong evidence (at least 1 item with contribution_score >= 0.3)
        if not valid_ids:
            return False, [], "reject"
        
        has_strong = any(e.get("contribution_score", 0.0) >= 0.3 for e in matching_ev_items)
        if has_strong:
            return True, valid_ids, "keep"
        else:
            logger.warning(f"Observation {finding.finding_id} lacks strong evidence. Rejecting.")
            return False, valid_ids, "reject"
            
    elif finding.finding_type == "inference":
        # Inference requires multi-source evidence (at least 2 valid evidence items)
        if len(valid_ids) >= 2:
            return True, valid_ids, "keep"
        else:
            logger.warning(f"Inference {finding.finding_id} lacks multi-source evidence ({len(valid_ids)} provided). Downgrading to hypothesis.")
            return False, valid_ids, "downgrade"
            
    elif finding.finding_type == "hypothesis":
        # Hypothesis requires candidate evidence (at least 1 valid evidence item)
        if not allow_hypotheses:
            return False, valid_ids, "reject"
            
        if len(valid_ids) >= 1:
            return True, valid_ids, "keep"
        else:
            logger.warning(f"Hypothesis {finding.finding_id} lacks candidate evidence. Rejecting.")
            return False, [], "reject"
            
    return False, [], "reject"

def verify_findings(
    findings: List[Finding],
    grounded_context: Dict[str, Any],
    allow_hypotheses: bool
) -> List[Finding]:
    """
    Step 6: Evidence Attribution Verifier
    Validates all findings against the grounded context evidence pool.
    Filters out unsupported findings, performs type downgrades, and returns verified findings.
    """
    evidence_pool = grounded_context.get("evidence", [])
    verified_findings: List[Finding] = []
    
    for f in findings:
        supported, valid_ids, action = verify_finding_attribution(f, evidence_pool, allow_hypotheses)
        
        if action == "keep":
            f.evidence_ids = valid_ids
            verified_findings.append(f)
        elif action == "downgrade":
            # Downgrade inference to hypothesis
            f.finding_type = "hypothesis"
            f.evidence_ids = valid_ids
            # Re-evaluate as hypothesis
            h_supported, h_ids, h_action = verify_finding_attribution(f, evidence_pool, allow_hypotheses)
            if h_action == "keep":
                verified_findings.append(f)
            else:
                logger.warning(f"Downgraded finding {f.finding_id} rejected after hypothesis check.")
        elif action == "reject":
            logger.warning(f"Finding {f.finding_id} ({f.finding_type}) is unsupported and has been rejected.")
            
    return verified_findings
