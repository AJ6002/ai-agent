import logging
import math
from datetime import datetime, timezone
from typing import List, Dict, Any, Optional

logger = logging.getLogger("advait_grounding_ranker")

def rank_evidence(
    evidence_items: List[Dict[str, Any]], 
    query_text: str,
    time_scope: Optional[Dict[str, Any]] = None
) -> List[Dict[str, Any]]:
    """
    Ranks evidence items based on temporal recency, severity, and keyword relevance.
    Updates the contribution_score in-place and sorts the list descending.
    """
    # 1. Parse target query center time
    target_dt = datetime.now(timezone.utc)
    if time_scope and time_scope.get("from") and time_scope.get("to"):
        try:
            from_dt = datetime.fromisoformat(time_scope["from"].replace("Z", "+00:00"))
            to_dt = datetime.fromisoformat(time_scope["to"].replace("Z", "+00:00"))
            target_dt = from_dt + (to_dt - from_dt) / 2
        except Exception as e:
            logger.warning(f"Failed to parse time_scope bounds for ranking: {e}")

    # 2. Parse query terms for relevance matching
    stop_words = {"what", "is", "the", "a", "an", "and", "or", "but", "in", "on", "at", "for", "with", "compare", "why", "did"}
    query_words = [
        w.strip().lower() 
        for w in query_text.replace("?", "").replace(",", " ").split() 
        if w.strip().lower() not in stop_words and len(w.strip()) > 1
    ]

    for item in evidence_items:
        # Calculate S_time (Recency)
        s_time = 1.0
        timestamp_str = item.get("timestamp")
        if timestamp_str and item.get("category") == "Observation":
            try:
                item_dt = datetime.fromisoformat(timestamp_str.replace("Z", "+00:00"))
                delta_hours = abs((target_dt - item_dt).total_seconds()) / 3600.0
                s_time = math.exp(-0.05 * delta_hours)
            except Exception as e:
                logger.warning(f"Failed to parse evidence timestamp '{timestamp_str}' for ranking: {e}")
                s_time = 0.5
                
        # Calculate S_severity (Impact)
        s_severity = 0.2
        val = item.get("value")
        if item.get("evidence_type") == "alarm":
            val_str = str(val).lower() if val else ""
            if "critical" in val_str or "high" in val_str:
                s_severity = 1.0
            elif "warning" in val_str or "medium" in val_str:
                s_severity = 0.5
            else:
                s_severity = 0.2
        elif item.get("evidence_type") == "incident":
            s_severity = 0.8
        elif item.get("evidence_type") == "failure_mode":
            s_severity = 0.6
            
        # Calculate S_relevance (Keyword Match)
        s_relevance = 0.0
        if query_words:
            desc = item.get("description", "").lower()
            matches = sum(1 for w in query_words if w in desc)
            s_relevance = matches / len(query_words)
            
        # Total Rank Score
        total_score = (0.4 * s_time) + (0.3 * s_severity) + (0.3 * s_relevance)
        item["contribution_score"] = round(min(max(total_score, 0.0), 1.0), 4)

    # Sort descending by contribution_score
    evidence_items.sort(key=lambda x: x["contribution_score"], reverse=True)
    return evidence_items
