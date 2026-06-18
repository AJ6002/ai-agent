import logging
import time
from datetime import datetime, timezone
from typing import Dict, Any, List

from assistant_api.reasoning.schemas import ReasoningOutputPackage, Finding, Recommendation
from assistant_api.reasoning.context_interpreter import interpret_context
from assistant_api.reasoning.strategy_selector import select_strategy
from assistant_api.reasoning.prompt_builder import build_prompt
from assistant_api.reasoning.llm_executor import execute_reasoning_llm
from assistant_api.reasoning.claim_parser import parse_claims
from assistant_api.reasoning.attribution_verifier import verify_findings
from assistant_api.reasoning.recommendation_validator import validate_recommendations
from assistant_api.reasoning.reasoning_confidence import calculate_reasoning_confidence

logger = logging.getLogger("advait_reasoning_package_builder")

async def build_reasoning_package(
    grounded_context: Dict[str, Any],
    user_query: str
) -> Dict[str, Any]:
    """
    Step 9: Reasoning Package Builder
    Orchestrates the entire reasoning pipeline (Steps 1-8) to produce the final Reasoning package.
    """
    # Grab context metrics
    context_confidence = grounded_context.get("confidence", 1.0)
    conflicts = grounded_context.get("conflicts_detected", [])
    data_gaps = grounded_context.get("data_gaps", [])
    primary_intent = grounded_context.get("context_metadata", {}).get("intent", "UNKNOWN")

    reasoning_trace = []

    # Step 1: Context Interpreter
    t0 = time.perf_counter()
    try:
        interpreter_config = interpret_context(grounded_context, primary_intent)
        status = "success"
    except Exception as e:
        status = "failed"
        raise e
    finally:
        reasoning_trace.append({
            "step": "Context Interpreter",
            "status": status,
            "duration_ms": round((time.perf_counter() - t0) * 1000)
        })

    # Step 2: Strategy Selector
    t0 = time.perf_counter()
    try:
        strategy_selection = select_strategy(primary_intent)
        status = "success"
    except Exception as e:
        status = "failed"
        raise e
    finally:
        reasoning_trace.append({
            "step": "Strategy Selector",
            "status": status,
            "duration_ms": round((time.perf_counter() - t0) * 1000)
        })

    # Step 3: Prompt Builder
    t0 = time.perf_counter()
    try:
        prompt = build_prompt(
            grounded_context=grounded_context,
            interpreter_config=interpreter_config,
            strategy_selection=strategy_selection,
            user_query=user_query
        )
        status = "success"
    except Exception as e:
        status = "failed"
        raise e
    finally:
        reasoning_trace.append({
            "step": "Prompt Builder",
            "status": status,
            "duration_ms": round((time.perf_counter() - t0) * 1000)
        })

    # Step 4: LLM Executor
    t0 = time.perf_counter()
    try:
        llm_output = await execute_reasoning_llm(prompt)
        status = "success"
    except Exception as e:
        status = "failed"
        raise e
    finally:
        reasoning_trace.append({
            "step": "LLM Executor",
            "status": status,
            "duration_ms": round((time.perf_counter() - t0) * 1000)
        })

    # --- Hydrate evidence pool with CONF-XXX conflict entries ---
    # Conflicts are assigned CONF-XXX IDs in the prompt; the LLM cites those IDs.
    # We must add them into the evidence pool so the attribution verifier can resolve them.
    raw_evidence = grounded_context.get("evidence", [])
    hydrated_evidence = list(raw_evidence)
    for ci, c in enumerate(conflicts, start=1):
        conf_id = c.get("conflict_id") or f"CONF-{ci:03d}"
        hydrated_evidence.append({
            "evidence_id": conf_id,
            "evidence_type": "conflict",
            "description": c.get("description", ""),
            "sources": c.get("sources", []),
            "contribution_score": 0.6,   # conflicts carry meaningful analytical weight
            "timestamp": None,
        })
    # Build a shallow copy of grounded_context with the hydrated pool
    hydrated_context = {**grounded_context, "evidence": hydrated_evidence}
    logger.info(
        f"Evidence pool hydrated: {len(raw_evidence)} evidence + {len(conflicts)} conflict(s) "
        f"= {len(hydrated_evidence)} total items available for attribution."
    )

    # Step 5: Claim Parser
    t0 = time.perf_counter()
    try:
        parsed_findings = parse_claims(
            llm_output=llm_output,
            max_findings=interpreter_config.max_findings,
            allow_hypotheses=interpreter_config.allow_hypotheses
        )
        status = "success"
    except Exception as e:
        status = "failed"
        raise e
    finally:
        reasoning_trace.append({
            "step": "Claim Parser",
            "status": status,
            "duration_ms": round((time.perf_counter() - t0) * 1000)
        })

    # Step 6: Evidence Attribution Verifier
    t0 = time.perf_counter()
    try:
        verified_findings = verify_findings(
            findings=parsed_findings,
            grounded_context=hydrated_context,
            allow_hypotheses=interpreter_config.allow_hypotheses
        )
        status = "success"
    except Exception as e:
        status = "failed"
        raise e
    finally:
        reasoning_trace.append({
            "step": "Evidence Attribution Verifier",
            "status": status,
            "duration_ms": round((time.perf_counter() - t0) * 1000)
        })

    # Step 7: Recommendation Validator
    t0 = time.perf_counter()
    try:
        unsupported_count = len(parsed_findings) - len(verified_findings)
        raw_recs = llm_output.get("recommendations", [])
        recs_models: List[Recommendation] = []
        for idx, r in enumerate(raw_recs):
            r_id = r.get("recommendation_id") or f"REC-{idx + 1:03d}"
            r_statement = r.get("statement") or ""
            r_basis = r.get("basis_finding_ids") or []
            if isinstance(r_basis, str):
                r_basis = [r_basis]
            recs_models.append(Recommendation(
                recommendation_id=r_id,
                statement=r_statement,
                basis_finding_ids=r_basis
            ))
        validated_recs, rec_warnings = validate_recommendations(
            recommendations=recs_models,
            verified_findings=verified_findings
        )
        status = "success"
    except Exception as e:
        status = "failed"
        raise e
    finally:
        reasoning_trace.append({
            "step": "Recommendation Validator",
            "status": status,
            "duration_ms": round((time.perf_counter() - t0) * 1000)
        })

    # Step 8: Reasoning Confidence Engine
    t0 = time.perf_counter()
    try:
        reasoning_confidence = calculate_reasoning_confidence(
            context_confidence=context_confidence,
            supported_findings_count=len(verified_findings),
            unsupported_findings_count=unsupported_count,
            conflicts_count=len(conflicts)
        )
        status = "success"
    except Exception as e:
        status = "failed"
        raise e
    finally:
        reasoning_trace.append({
            "step": "Reasoning Confidence Engine",
            "status": status,
            "duration_ms": round((time.perf_counter() - t0) * 1000)
        })

    # Step 9: Reasoning Package Builder
    t0 = time.perf_counter()
    try:
        limitations: List[str] = []
        if context_confidence < 0.5:
            limitations.append("Context confidence is low, which may impact finding accuracy.")
        if conflicts:
            limitations.append(f"Unresolved telemetry/alarm data conflicts were detected: {len(conflicts)} items.")
        if data_gaps:
            limitations.append(f"Data gaps in source systems limit reasoning breadth: {', '.join(data_gaps)}.")
        for warn in rec_warnings:
            limitations.append(warn)
        status = "success"
    except Exception as e:
        status = "failed"
        raise e
    finally:
        reasoning_trace.append({
            "step": "Package Builder",
            "status": status,
            "duration_ms": round((time.perf_counter() - t0) * 1000)
        })

    # Assemble reasoning package matching ReasoningOutputPackage model
    from assistant_api.reasoning.schemas import ReasoningAnswer, ReasoningDebug
    ans = ReasoningAnswer(
        summary=llm_output.get("summary") or "Failed to summarize findings.",
        reasoning_mode=interpreter_config.reasoning_mode,
        findings=verified_findings,
        recommendations=validated_recs,
        limitations=limitations,
        unresolved_conflicts=conflicts,
        context_confidence=context_confidence,
        reasoning_confidence=reasoning_confidence,
        visualization_type=llm_output.get("visualization_type") or "NONE"
    )
    dbg = ReasoningDebug(
        prompt=prompt,
        raw_llm_output=llm_output,
        verified_claims=verified_findings
    )
    pkg = ReasoningOutputPackage(
        answer=ans,
        reasoning_trace=reasoning_trace,
        debug=dbg
    )
    return pkg.model_dump()

