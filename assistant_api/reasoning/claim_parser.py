import re
import logging
from typing import Dict, Any, List
from assistant_api.reasoning.schemas import Finding

logger = logging.getLogger("advait_reasoning_claim_parser")

def infer_finding_type(statement: str) -> str:
    """Infers finding type based on linguistic cues in the finding statement."""
    statement_lower = statement.lower()
    
    hypothesis_keywords = [
        "hypothesis", "hypothesize", "might", "could", "maybe", 
        "possible", "possibly", "suspect", "potential", "potentially", 
        "perhaps", "speculate", "speculative"
    ]
    inference_keywords = [
        "inference", "infer", "correlated", "correlate", "due to", 
        "leads to", "indicates", "suggests", "consequently", "therefore", 
        "associated with", "likely", "probably", "result of", "caused by"
    ]
    
    if any(k in statement_lower for k in hypothesis_keywords):
        return "hypothesis"
    elif any(k in statement_lower for k in inference_keywords):
        return "inference"
    else:
        return "observation"

def parse_claims(
    llm_output: Dict[str, Any],
    max_findings: int,
    allow_hypotheses: bool
) -> List[Finding]:
    """
    Step 5: Claim Parser
    Normalizes LLM findings list, infers missing finding types, and truncates if needed.
    """
    raw_findings = llm_output.get("findings", [])
    parsed_findings: List[Finding] = []
    
    for idx, f in enumerate(raw_findings):
        # Generate clean ID if missing or malformed
        f_id = f.get("finding_id") or f"FND-{idx + 1:03d}"
        statement = f.get("statement") or ""
        
        # Check and normalize finding type
        f_type = f.get("finding_type") or ""
        f_type = f_type.lower().strip()
        if f_type not in ["observation", "inference", "hypothesis"]:
            f_type = infer_finding_type(statement)
            
        # Enforce allow_hypotheses restriction (downgrade to inference if hypotheses are not allowed)
        if not allow_hypotheses and f_type == "hypothesis":
            logger.info(f"Hypotheses are disabled by interpreter. Downgrading {f_id} to inference.")
            f_type = "inference"
            
        evidence_ids = f.get("evidence_ids") or []
        if isinstance(evidence_ids, str):
            evidence_ids = [evidence_ids]
            
        parsed_findings.append(Finding(
            finding_id=f_id,
            statement=statement,
            finding_type=f_type,
            evidence_ids=evidence_ids
        ))
        
    # Truncate findings if count exceeds max_findings
    if len(parsed_findings) > max_findings:
        logger.warning(f"Findings count ({len(parsed_findings)}) exceeds limit ({max_findings}). Truncating.")
        parsed_findings = parsed_findings[:max_findings]
        
    return parsed_findings
