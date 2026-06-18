import re
from typing import List, Tuple, Dict, Any
from assistant_api.reasoning.phase8.schemas import Citation

def build_citations(
    answer_text: str,
    grounded_context: dict,
    reasoning_package: dict
) -> Tuple[str, List[Citation]]:
    """
    Citation Builder — deterministic parser.
    Parses answer_text for inline evidence/finding citations (e.g., [ALM-101], [EVD-002]).
    Resolves source details, sets confidence scores, and outputs citations.
    """
    citations: List[Citation] = []
    
    # Extract findings and evidence lists to resolve references
    findings = reasoning_package.get("answer", {}).get("findings", [])
    evidence = grounded_context.get("evidence", [])
    
    findings_map = {f.get("finding_id"): f for f in findings if f.get("finding_id")}
    evidence_map = {e.get("evidence_id"): e for e in evidence if e.get("evidence_id")}
    
    # Split text into sentences/lines to identify statements
    # Simple split by punctuation followed by space
    sentences = re.split(r'(?<=[.!?])\s+', answer_text)
    
    annotated_sentences = []
    cit_idx = 1
    
    for sentence in sentences:
        if not sentence.strip():
            continue
            
        # Find all cited IDs like [ALM-101] or [EVD-002]
        matches = re.findall(r'\[([A-Za-z0-9_\-]+)\]', sentence)
        
        if matches:
            sentence_citations = []
            for match in matches:
                # Resolve the match against evidence or findings
                source_agent = "unknown_agent"
                confidence = 0.5
                evidence_ids = []
                
                if match in evidence_map:
                    ev_item = evidence_map[match]
                    source_agent = ev_item.get("provenance", {}).get("agent") or f"{ev_item.get('evidence_type')}_agent"
                    confidence = ev_item.get("contribution_score") or 0.9
                    evidence_ids = [match]
                elif match in findings_map:
                    f_item = findings_map[match]
                    source_agent = "reasoning_agent"
                    confidence = reasoning_package.get("answer", {}).get("reasoning_confidence") or 0.85
                    evidence_ids = f_item.get("evidence_ids", [])
                else:
                    # Treat the match ID itself as the evidence ID
                    evidence_ids = [match]
                    
                citation_id = f"CIT-{cit_idx:03d}"
                cit_idx += 1
                
                cit = Citation(
                    citation_id=citation_id,
                    statement=sentence,
                    evidence_ids=evidence_ids,
                    source_agent=source_agent,
                    confidence=round(float(confidence), 2)
                )
                citations.append(cit)
                sentence_citations.append(citation_id)
                
            # Replace raw cited IDs with citation IDs in the sentence
            annotated_sentence = sentence
            for match, cit_id in zip(matches, sentence_citations):
                annotated_sentence = annotated_sentence.replace(f"[{match}]", f"[{cit_id}]")
            annotated_sentences.append(annotated_sentence)
        else:
            # No citations in this sentence
            annotated_sentences.append(sentence)
            
    annotated_answer = " ".join(annotated_sentences)
    return annotated_answer, citations
