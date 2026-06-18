import os
import logging
from typing import Dict, Any, List
from assistant_api.reasoning.schemas import ContextInterpreterConfigs, StrategySelection

logger = logging.getLogger("advait_reasoning_prompt_builder")

def build_prompt(
    grounded_context: Dict[str, Any],
    interpreter_config: ContextInterpreterConfigs,
    strategy_selection: StrategySelection,
    user_query: str
) -> str:
    """
    Step 3: Prompt Builder
    Constructs a grounded prompt containing system rules, strategy template, evidence context,
    conflicts, data gaps, and constraints.
    """
    # 1. Load the template from the template file
    template_name = strategy_selection.template
    template_dir = os.path.join(os.path.dirname(__file__), "templates")
    template_path = os.path.join(template_dir, template_name)
    
    template_content = ""
    try:
        with open(template_path, "r", encoding="utf-8") as f:
            template_content = f.read()
    except Exception as e:
        logger.error(f"Failed to read template {template_name} from {template_path}: {e}")
        template_content = "Perform standard industrial reasoning based on the provided evidence."

    # 2. Slice evidence based on interpreter budget
    evidence_list = grounded_context.get("evidence", [])
    budget = interpreter_config.evidence_budget
    top_evidence = evidence_list[:budget]
    
    # 3. Format prompt sections
    system_rules = (
        "SYSTEM RULES:\n"
        "- Base your reasoning ONLY on the supplied evidence.\n"
        "- Do not invent sources, timestamps, or values.\n"
        "- If information is missing, note it in data gaps or limitations.\n"
    )
    
    constraints_section = (
        "CONSTRAINTS:\n"
        f"- Allowed to suggest recommendations: {interpreter_config.allow_recommendations}\n"
        f"- Allowed to suggest speculative hypotheses: {interpreter_config.allow_hypotheses}\n"
        f"- Maximum findings count: {interpreter_config.max_findings}\n"
    )

    evidence_str_list = []
    for idx, ev in enumerate(top_evidence):
        ev_id = ev.get("evidence_id", f"EV-{idx}")
        ev_type = ev.get("evidence_type", "observation")
        desc = ev.get("description", "")
        ts = ev.get("timestamp") or "N/A"
        val = ev.get("value")
        unit = ev.get("unit") or ""
        val_str = f" Value: {val} {unit}" if val is not None else ""
        evidence_str_list.append(f"[{ev_id}] ({ev_type}) {desc}{val_str} [Time: {ts}]")
    
    # 3b. Assign CONF-XXX IDs to conflicts and include them in evidence section
    # so the LLM can cite them by ID in evidence_ids.
    conflicts = grounded_context.get("conflicts_detected", [])
    conflict_evidence_lines: List[str] = []
    for ci, c in enumerate(conflicts, start=1):
        conf_id = c.get("conflict_id") or f"CONF-{ci:03d}"
        desc = c.get("description", "")
        sources = ", ".join(c.get("sources", []))
        resolution = c.get("resolution_status") or "unresolved"
        conflict_evidence_lines.append(
            f"[{conf_id}] (conflict) {desc} (Sources: {sources}) [Resolution: {resolution}]"
        )
    if conflict_evidence_lines:
        evidence_str_list.extend(conflict_evidence_lines)
        logger.info(f"Injected {len(conflict_evidence_lines)} conflict(s) as CONF-XXX evidence items into prompt.")

    evidence_section = "EVIDENCE CONTEXT:\n" + ("\n".join(evidence_str_list) if evidence_str_list else "No evidence provided.")

    conflicts_section = "DETECTED CONFLICTS (also listed above with CONF-XXX IDs as citable evidence):\n" + (
        "\n".join(
            f"- [{c.get('conflict_id') or f'CONF-{i+1:03d}'}] {c.get('description', '')} (Sources: {', '.join(c.get('sources', []))})"
            for i, c in enumerate(conflicts)
        ) if conflicts else "None"
    )

    data_gaps = grounded_context.get("data_gaps", [])
    data_gaps_str_list = [f"- Missing: {gap}" for gap in data_gaps]
    data_gaps_section = "DATA GAPS:\n" + ("\n".join(data_gaps_str_list) if data_gaps_str_list else "None")

    user_query_section = f"USER QUERY:\n{user_query}"

    output_instructions = (
        "OUTPUT FORMAT:\n"
        "You must respond ONLY with a single valid JSON object. Do not include markdown backticks (such as ```json) or any other wrapping text. Use this exact schema:\n"
        "{\n"
        "  \"summary\": \"A concise engineering summary of the case,\",\n"
        "  \"visualization_type\": \"TREND_CHART | COMPARISON | ALARM_SEQUENCE | KPI_SUMMARY | RCA | NONE\",\n"
        "  \"findings\": [\n"
        "    {\n"
        "      \"finding_id\": \"FND-001\",\n"
        "      \"statement\": \"A clear statement of the finding,\",\n"
        "      \"finding_type\": \"observation | inference | hypothesis\",\n"
        "      \"evidence_ids\": [\"evidence_id_1\", \"evidence_id_2\"]\n"
        "    }\n"
        "  ],\n"
        "  \"recommendations\": [\n"
        "    {\n"
        "      \"recommendation_id\": \"REC-001\",\n"
        "      \"statement\": \"Actionable recommendation statement,\",\n"
        "      \"basis_finding_ids\": [\"FND-001\"]\n"
        "    }\n"
        "  ]\n"
        "}"
    )

    full_prompt = (
        f"{system_rules}\n"
        f"REASONING STRATEGY ({strategy_selection.strategy}):\n"
        f"{template_content}\n\n"
        f"{constraints_section}\n"
        f"{evidence_section}\n\n"
        f"{conflicts_section}\n\n"
        f"{data_gaps_section}\n\n"
        f"{user_query_section}\n\n"
        f"{output_instructions}"
    )
    
    return full_prompt
