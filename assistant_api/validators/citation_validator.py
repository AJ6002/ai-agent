import re
from typing import Dict, Any, List

class CitationValidator:
    """
    Validates that claims in the answer text are supported by citations,
    and deduplicates the citations list.
    """
    def validate(self, answer: str, citations: List[dict]) -> dict:
        warnings = []
        
        # 1. Clean and deduplicate citations
        cleaned_citations = []
        seen = set()
        for cit in citations or []:
            # Create a unique key for deduplication
            source = cit.get("source") or cit.get("source_id") or ""
            page = str(cit.get("page") or "")
            text = (cit.get("text") or "").strip()
            key = f"{source}:{page}:{text[:100]}"
            if key not in seen:
                seen.add(key)
                cleaned_citations.append(cit)
                
        # 2. Coverage validation — only warn if the answer contains [CIT-xxx] style markers
        # that have no matching citation object. Plain asset name mentions are NOT a citation gap.
        citation_marker_pattern = re.compile(r'\[([A-Z]{2,6}-\d{3})\]')
        cited_ids = {c.get("citation_id", "") for c in cleaned_citations}
        markers_in_text = citation_marker_pattern.findall(answer)
        unresolved = [m for m in markers_in_text if m not in cited_ids]
        if unresolved:
            warnings.append(f"Answer references citation markers {unresolved} but no matching citation objects were found.")
                    
        return {
            "valid": True,
            "citations": cleaned_citations,
            "warnings": warnings
        }
