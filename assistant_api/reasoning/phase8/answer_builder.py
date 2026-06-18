import json
import logging
import httpx
import asyncio
from typing import List, Dict, Any
from assistant_api.config import (
    GEMINI_API_KEY,
    GEMINI_API_KEY_2,
    GEMINI_MODEL,
    OLLAMA_API_KEY,
    OLLAMA_MODEL,
    MINIMAX_API_KEY,
    MINIMAX_MODEL
)
from assistant_api.reasoning.phase8.schemas import SynthesisStrategy, CorrelatedEvidenceGraph

logger = logging.getLogger("advait_reasoning_answer_builder")

RCA_TEMPLATE = """You are an expert industrial reliability engineer performing Root Cause Analysis (RCA).
Synthesize a comprehensive, professional, evidence-backed Markdown report answering the user's query: "{query}"

Intermediate Findings:
{findings}

Proposed Recommendations:
{recommendations}

Potential Conflicts & Data Gaps:
{limitations}

Evidence Context:
{evidence}

Guidelines:
1. Address the root cause directly, citing findings and telemetry evidence.
2. Every claim or statement in your answer MUST be cited using the exact evidence IDs (e.g. [ALM-101], [EVD-002]) in square brackets.
3. Be professional and objective. Avoid conversational preambles.
"""

COMPLIANCE_TEMPLATE = """You are an industrial compliance specialist.
Synthesize a professional compliance verification Markdown report for the query: "{query}"

Intermediate Findings:
{findings}

Proposed Recommendations:
{recommendations}

Potential Conflicts & Data Gaps:
{limitations}

Evidence Context:
{evidence}

Guidelines:
1. Clearly state the compliance status of the asset(s) and any regulatory violations.
2. Link every statement to its evidence ID (e.g. [FND-001], [EVD-002]) in square brackets.
3. Keep the tone formal and regulatory-compliant.
"""

TREND_TEMPLATE = """You are an industrial telemetry analyst.
Synthesize a professional data trend report for the query: "{query}"

Intermediate Findings:
{findings}

Evidence Context:
{evidence}

Guidelines:
1. Describe the key spikes, deviations, or stable conditions observed in the trend readings.
2. Cite specific telemetry evidence IDs (e.g. [TRD-001]) in square brackets.
3. Keep it brief, factual, and quantitative.
"""

DEFAULT_TEMPLATE = """You are an industrial AI assistant.
Synthesize a professional Markdown report answering the user's query: "{query}"

Intermediate Findings:
{findings}

Proposed Recommendations:
{recommendations}

Potential Conflicts & Data Gaps:
{limitations}

Evidence Context:
{evidence}

Guidelines:
1. Write a clear, structured Markdown response.
2. Cite specific evidence IDs (e.g. [ALM-101], [EVD-001]) in square brackets for every fact mentioned.
3. Do not add casual filler text.
"""

async def build_answer(
    strategy: SynthesisStrategy,
    user_query: str,
    reasoning_package: dict,
    correlated_graph: CorrelatedEvidenceGraph
) -> str:
    """
    Step 5: Answer Builder.
    If Phase 7 already produced a non-trivial summary (same source the CLI uses),
    format it directly to avoid a second LLM call that diverges from the CLI answer.
    Only falls through to LLM synthesis when no Phase 7 summary exists.
    """
    ans = reasoning_package.get("answer", {})

    # --- Primary path: reuse Phase 7 summary (same as CLI) ---
    existing_summary = (ans.get("summary") or "").strip()
    findings_list = ans.get("findings", [])
    recommendations_list = ans.get("recommendations", [])

    if existing_summary and existing_summary not in (
        "AI Reasoning is currently unavailable. No structured findings could be generated.",
        "N/A", ""
    ):
        # Build a formatted markdown answer from Phase 7 outputs — no second LLM call
        lines = [existing_summary]

        if findings_list:
            lines.append("\n\n**Key Findings:**")
            for f in findings_list:
                fid = f.get("finding_id", "")
                stmt = f.get("statement", "")
                ev_ids = ", ".join(f.get("evidence_ids", []))
                lines.append(f"- **[{fid}]** {stmt}" + (f" *(Evidence: {ev_ids})*" if ev_ids else ""))

        if recommendations_list:
            lines.append("\n\n**Recommendations:**")
            for r in recommendations_list:
                rid = r.get("recommendation_id", "")
                stmt = r.get("statement", "")
                basis = ", ".join(r.get("basis_finding_ids", []))
                lines.append(f"- **[{rid}]** {stmt}" + (f" *(Basis: {basis})*" if basis else ""))

        limitations = ans.get("limitations", [])
        if limitations:
            lines.append("\n\n**Limitations / Data Gaps:**")
            for lim in limitations:
                lines.append(f"- {lim}")

        return "\n".join(lines)

    # --- Fallback path: call LLM when Phase 7 produced nothing useful ---
    limitations_list = ans.get("limitations", []) + reasoning_package.get("grounded_context", {}).get("data_gaps", [])
    
    findings_str = "\n".join([f"- [{f.get('finding_id')}] {f.get('statement')}" for f in findings_list]) if findings_list else "None"
    recs_str = "\n".join([f"- [{r.get('recommendation_id')}] {r.get('statement')}" for r in recommendations_list]) if recommendations_list else "None"
    lims_str = "\n".join([f"- {l}" for l in limitations_list]) if limitations_list else "None"
    
    evidence_str = ""
    for cluster in correlated_graph.clusters:
        evidence_str += f"\nEvidence Cluster: {cluster.reason}\n"
        for node in correlated_graph.nodes:
            if node.evidence_id in cluster.evidence_ids:
                ts_str = f" @ {node.timestamp}" if node.timestamp else ""
                val_str = f" Value: {node.content.get('value')}" if node.content.get("value") is not None else ""
                desc = node.content.get("description", "")
                evidence_str += f"  - [{node.evidence_id}] ({node.source_agent}){ts_str}{val_str} {desc}\n"

    if strategy == SynthesisStrategy.RCA_SYNTHESIS:
        prompt = RCA_TEMPLATE.format(query=user_query, findings=findings_str, recommendations=recs_str, limitations=lims_str, evidence=evidence_str)
    elif strategy == SynthesisStrategy.COMPLIANCE_SYNTHESIS:
        prompt = COMPLIANCE_TEMPLATE.format(query=user_query, findings=findings_str, recommendations=recs_str, limitations=lims_str, evidence=evidence_str)
    elif strategy == SynthesisStrategy.TREND_SYNTHESIS:
        prompt = TREND_TEMPLATE.format(query=user_query, findings=findings_str, evidence=evidence_str)
    else:
        prompt = DEFAULT_TEMPLATE.format(query=user_query, findings=findings_str, recommendations=recs_str, limitations=lims_str, evidence=evidence_str)

    # Invoke LLM
    keys = [k for k in [GEMINI_API_KEY, GEMINI_API_KEY_2] if k]
    if keys:
        payload = {
            "contents": [{"parts": [{"text": prompt}]}]
        }
        for idx, key in enumerate(keys):
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent?key={key}"
            try:
                logger.info(f"Answer Builder: Invoking Gemini model {GEMINI_MODEL} (Key #{idx + 1})...")
                async with httpx.AsyncClient(timeout=8.0) as client:
                    resp = await client.post(url, json=payload)
                if resp.status_code == 200:
                    data = resp.json()
                    return data["candidates"][0]["content"]["parts"][0]["text"].strip()
                logger.warning(f"Gemini API returned status {resp.status_code}: {resp.text[:200]}")
            except (httpx.TimeoutException, asyncio.TimeoutError):
                logger.error(f"Gemini API Key #{idx + 1} timed out.")
            except Exception as e:
                logger.error(f"Gemini API Key #{idx + 1} crashed: {e}")

    # Fallback to Ollama
    if OLLAMA_API_KEY:
        url = "http://localhost:11434/api/chat"
        payload = {
            "model": OLLAMA_MODEL,
            "messages": [
                {"role": "system", "content": "You are a reliability engineer. Respond in clear markdown format. Avoid conversational preamble."},
                {"role": "user", "content": prompt}
            ],
            "stream": False
        }
        headers = {
            "Authorization": f"Bearer {OLLAMA_API_KEY}",
            "X-API-Key": OLLAMA_API_KEY,
            "Content-Type": "application/json"
        }
        try:
            logger.info(f"Answer Builder: Invoking fallback GPT OSS Ollama model {OLLAMA_MODEL}...")
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.post(url, json=payload, headers=headers)
            if resp.status_code == 200:
                data = resp.json()
                return data["message"]["content"].strip()
            logger.error(f"Ollama API returned status {resp.status_code}: {resp.text[:200]}")
        except Exception as e:
            logger.error(f"Fallback GPT OSS Ollama LLM execution failed: {e}")

    # Fallback to MiniMax
    if MINIMAX_API_KEY:
        url = "https://integrate.api.nvidia.com/v1/chat/completions"
        payload = {
            "model": MINIMAX_MODEL,
            "messages": [
                {"role": "system", "content": "You are a reliability engineer. Respond in clear markdown format. Avoid conversational preamble."},
                {"role": "user", "content": prompt}
            ],
            "temperature": 0.1,
            "max_tokens": 1024,
            "stream": False
        }
        headers = {
            "Authorization": f"Bearer {MINIMAX_API_KEY}",
            "Content-Type": "application/json"
        }
        try:
            logger.info(f"Answer Builder: Invoking fallback MiniMax model {MINIMAX_MODEL}...")
            async with httpx.AsyncClient(timeout=8.0) as client:
                resp = await client.post(url, json=payload, headers=headers)
            if resp.status_code == 200:
                data = resp.json()
                return data["choices"][0]["message"]["content"].strip()
            logger.error(f"MiniMax API returned status {resp.status_code}: {resp.text[:200]}")
        except Exception as e:
            logger.error(f"Fallback MiniMax LLM execution failed: {e}")

    # Pure fallback answer
    return (
        f"Diagnostic Summary:\n{findings_str}\n\n"
        "Recommendations:\n{recs_str}\n\n"
        "AI reasoning synthesis is currently unavailable due to API errors."
    )
