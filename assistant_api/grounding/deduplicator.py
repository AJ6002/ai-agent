import logging
from typing import List, Dict, Any

logger = logging.getLogger("advait_grounding_deduplicator")

def deduplicate_evidence(evidence_items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Deduplicates identical evidence items based on their evidence_id, value, and description.
    Preserves conflicting duplicates (same evidence_id but different values/descriptions) 
    so they can be resolved by the conflict resolution layer.
    """
    seen = set()
    deduped = []
    
    for item in evidence_items:
        eid = item.get("evidence_id")
        val = item.get("value")
        desc = item.get("description")
        # Identical key tuple
        key = (eid, str(val), str(desc))
        
        if key in seen:
            logger.info(f"Deduplicated identical evidence item: {key}")
            continue
        seen.add(key)
        deduped.append(item)
        
    return deduped
