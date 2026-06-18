import logging
import time
from typing import List, Dict, Any
from assistant_api.reasoning.phase8.schemas import SynthesisStrategy
from assistant_api.reasoning.phase8.readiness import check_phase8_readiness, get_degraded_fallback
from assistant_api.reasoning.phase8.query_analyzer import analyze_query
from assistant_api.reasoning.phase8.evidence_correlator import correlate_evidence
from assistant_api.reasoning.phase8.reasoning_router import route_synthesis
from assistant_api.reasoning.phase8.answer_builder import build_answer
from assistant_api.reasoning.phase8.citation_builder import build_citations
from assistant_api.reasoning.phase8.confidence_scorer import calculate_composite_confidence
from assistant_api.reasoning.phase8.follow_up_generator import generate_follow_ups
from assistant_api.reasoning.phase8.visualization.visualization_pipeline import run_visualization_pipeline
from assistant_api.reasoning.phase8.response_assembler import assemble_response

logger = logging.getLogger("advait_reasoning_synthesizer")

async def run_phase8_synthesis(
    grounded_context: dict,
    reasoning_package: dict,
    primary_intent: str,
    secondary_intents: List[str],
    reasoning_mode: str,
    user_query: str,
    visualization_intent: str = "NONE"
) -> dict:
    """
    Phase 8 Orchestrator — pipeline runner.
    Runs the full Phase 8 synthesis flow in sequence.
    """
    trace = []
    try:
        # 1. Readiness Check
        start_time = time.perf_counter()
        is_ready, reason = check_phase8_readiness(grounded_context, reasoning_package)
        duration = int((time.perf_counter() - start_time) * 1000)
        trace.append({"step": "check_readiness", "status": "success" if is_ready else "failed", "duration_ms": duration})
        
        if not is_ready:
            logger.warning(f"Phase 8 Readiness failed: {reason}. Returning degraded fallback.")
            fallback = get_degraded_fallback(reason, user_query)
            fallback_dump = fallback.model_dump()
            fallback_dump["phase8_trace"] = trace
            return fallback_dump
            
        # 2. Query Analysis (Classification Strategy)
        start_time = time.perf_counter()
        strategy = analyze_query(primary_intent, secondary_intents, reasoning_mode)
        duration = int((time.perf_counter() - start_time) * 1000)
        trace.append({"step": "analyze_query", "status": "success", "duration_ms": duration, "strategy": strategy.value})
        
        # 3. Evidence Correlation
        start_time = time.perf_counter()
        correlated_graph = correlate_evidence(grounded_context, reasoning_package)
        duration = int((time.perf_counter() - start_time) * 1000)
        trace.append({"step": "correlate_evidence", "status": "success", "duration_ms": duration})
        
        # 4. Routing Decision (LLM vs aggregation direct)
        start_time = time.perf_counter()
        route = route_synthesis(strategy, grounded_context, reasoning_package)
        duration = int((time.perf_counter() - start_time) * 1000)
        trace.append({"step": "route_synthesis", "status": "success", "duration_ms": duration, "route": route})
        
        # 5. Answer Generation
        start_time = time.perf_counter()
        if route == "llm_synthesis":
            raw_answer = await build_answer(strategy, user_query, reasoning_package, correlated_graph)
        else:  # route == "aggregation_direct"
            # Zero-LLM direct formatter
            evidence = grounded_context.get("evidence", [])
            counts_by_type = {}
            for ev in evidence:
                etype = ev.get("evidence_type", "other")
                counts_by_type[etype] = counts_by_type.get(etype, 0) + 1
                
            if not evidence:
                raw_answer = "No records matching the aggregation query criteria were found."
            else:
                counts_str = ", ".join([f"{count} {etype}(s)" for etype, count in counts_by_type.items()])
                raw_answer = f"Deterministic Aggregation Output: Found {counts_str} matching your query in the selected time range."
                
        duration = int((time.perf_counter() - start_time) * 1000)
        trace.append({"step": "generate_answer", "status": "success", "duration_ms": duration})
        
        # 6. Citation Linkage
        start_time = time.perf_counter()
        annotated_answer, citations = build_citations(raw_answer, grounded_context, reasoning_package)
        duration = int((time.perf_counter() - start_time) * 1000)
        trace.append({"step": "build_citations", "status": "success", "duration_ms": duration, "citations_count": len(citations)})
        
        # 7. Confidence Scorer
        start_time = time.perf_counter()
        gc_conf = grounded_context.get("confidence", 1.0)
        rc_conf = reasoning_package.get("answer", {}).get("reasoning_confidence", 1.0)
        composite_conf = calculate_composite_confidence(
            grounded_context_confidence=gc_conf,
            reasoning_confidence=rc_conf,
            citations=citations,
            answer_text=annotated_answer,
            evidence_correlation_score=correlated_graph.correlation_score
        )
        duration = int((time.perf_counter() - start_time) * 1000)
        trace.append({"step": "score_confidence", "status": "success", "duration_ms": duration})
        
        # 8. Follow-up Generation
        start_time = time.perf_counter()
        follow_ups = generate_follow_ups(strategy, grounded_context)
        duration = int((time.perf_counter() - start_time) * 1000)
        trace.append({"step": "generate_follow_ups", "status": "success", "duration_ms": duration})
        
        # 9. Visualization Pipeline Execution
        start_time = time.perf_counter()
        ui_layout = run_visualization_pipeline(primary_intent, strategy, grounded_context, reasoning_package, visualization_intent)
        duration = int((time.perf_counter() - start_time) * 1000)
        trace.append({"step": "run_visualization_pipeline", "status": "success", "duration_ms": duration})
        
        # 10. Response Package Assembly
        start_time = time.perf_counter()
        reasoning_summary = reasoning_package.get("answer", {}).get("summary", "N/A")
        if len(reasoning_summary) > 100:
            reasoning_summary = reasoning_summary[:97] + "..."
            
        recs = []
        for idx, r in enumerate(reasoning_package.get("answer", {}).get("recommendations", [])):
            recs.append({
                "recommendation_id": r.get("recommendation_id") or f"REC-{idx+1:03d}",
                "statement": r.get("statement") or ""
            })
            
        assembled_pkg = assemble_response(
            answer=annotated_answer,
            citations=citations,
            confidence=composite_conf,
            recommendations=recs,
            follow_ups=follow_ups,
            visualizations=ui_layout,
            reasoning_summary=reasoning_summary,
            phase8_trace=trace
        )
        duration = int((time.perf_counter() - start_time) * 1000)
        trace.append({"step": "assemble_response", "status": "success", "duration_ms": duration})
        
        assembled_pkg["phase8_trace"] = trace
        return assembled_pkg
    except Exception as e:
        logger.error(f"Error in Phase 8 synthesis: {e}", exc_info=True)
        trace.append({"step": "error_handler", "status": "failed", "error": str(e)})
        fallback = get_degraded_fallback(f"Internal synthesis error: {str(e)}", user_query)
        fallback_dump = fallback.model_dump()
        fallback_dump["phase8_trace"] = trace
        return fallback_dump
