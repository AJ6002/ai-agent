import logging
from typing import Dict, Any, List
from assistant_api.grounding.schemas import GroundedContextPackage
from assistant_api.grounding.validators import validate_agent_results
from assistant_api.grounding.source_mapper import map_sources_and_evidence
from assistant_api.grounding.deduplicator import deduplicate_evidence
from assistant_api.grounding.ranker import rank_evidence
from assistant_api.grounding.conflict_resolver import resolve_conflicts
from assistant_api.grounding.confidence_engine import calculate_confidence
from assistant_api.grounding.context_builder import evaluate_readiness_and_metadata

logger = logging.getLogger("advait_grounding_package_builder")

def build_grounded_context(
    results: Dict[str, Any],
    status: Dict[str, Any],
    errors: List[str],
    intent: str,
    time_scope: Dict[str, Any],
    scope: str,
    target_assets: List[str],
    expected_agents: List[str]
) -> Dict[str, Any]:
    """
    Orchestrates the context aggregation & grounding pipeline:
    Validate → Map → Deduplicate → Rank → Resolve Conflicts → Confidence → Build Package.
    
    Returns:
        The serialized GroundedContextPackage dict.
    """
    logger.info("Executing Phase 6 Context Aggregation & Grounding pipeline")
    
    # 1. Validate
    validation_warnings = validate_agent_results(results, status)
    
    # Map validation errors to retrieval_errors
    retrieval_errors = []
    for err in validation_warnings:
        retrieval_errors.append({
            "agent": err["agent"],
            "error": err["error"]
        })
    # Also include raw agent execution exceptions
    for raw_err in errors:
        retrieval_errors.append({
            "agent": "orchestrator_execution",
            "error": str(raw_err)
        })

    # 2. Map
    source_refs, evidence_items = map_sources_and_evidence(results, status, expected_agents)
    
    # 3. Deduplicate
    deduplicated_items = deduplicate_evidence(evidence_items)
    
    # 4. Rank
    ranked_items = rank_evidence(deduplicated_items, time_scope.get("query_text", ""), time_scope)
    
    # 5. Resolve Conflicts
    resolved_items, conflicts_detected = resolve_conflicts(ranked_items)
    
    # 6. Calculate Confidence
    confidence = calculate_confidence(source_refs, conflicts_detected, retrieval_errors)
    
    # 7. Evaluate Readiness & Metadata
    ready, data_gaps, metadata, grouped_evidence = evaluate_readiness_and_metadata(
        resolved_items,
        intent,
        time_scope,
        scope,
        target_assets
    )
    
    # 8. Calculate Completeness
    complete_sources = sum(1 for s in source_refs if s.get("completeness") == "complete")
    ret_completeness = round(complete_sources / len(source_refs), 2) if source_refs else 1.0

    # Separate future incidents and work orders evidence for schema support
    incident_evidence = [x for x in resolved_items if x.get("evidence_type") == "incident"]
    work_order_evidence = [x for x in resolved_items if x.get("evidence_type") == "report"]

    package = GroundedContextPackage(
        context_metadata=metadata,
        evidence=resolved_items,
        grouped_evidence=grouped_evidence,
        source_refs=source_refs,
        conflicts_detected=conflicts_detected,
        data_gaps=data_gaps,
        retrieval_completeness=ret_completeness,
        confidence=confidence,
        ready_for_reasoning=ready,
        retrieval_errors=retrieval_errors,
        incident_evidence=incident_evidence,
        work_order_evidence=work_order_evidence
    )
    
    logger.info(f"Context Grounding complete: ready_for_reasoning={ready} | confidence={confidence}")
    return package.model_dump()
