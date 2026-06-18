import re
import copy
from typing import Dict, Any, List

class SecurityValidator:
    """
    Enforces role-based data masking (redacting sensitive telemetry/cost parameters)
    and validates widget permissions based on user roles (Operator vs Manager vs Auditor).
    """
    def validate(self, response_package: Dict[str, Any], role: str) -> dict:
        response_package = copy.deepcopy(response_package)
        warnings = []
        role = (role or "Operator").lower()
        
        # 1. Mask sensitive telemetry or text contents
        answer = response_package.get("answer", "")
        recommendations = response_package.get("recommendations", [])
        
        # Operator role constraints: no financial data
        if role == "operator":
            # Mask cost references in text
            cost_pattern = re.compile(r'\b(\d+\s*(?:usd|dollars|euros|in cost|costing))\b|\$\d+', re.IGNORECASE)
            if cost_pattern.search(answer):
                answer = cost_pattern.sub("[REDACTED COST]", answer)
                warnings.append("Cost parameters were redacted from the output content.")
                
            # Filter cost-related recommendations
            filtered_recs = []
            for rec in recommendations:
                if isinstance(rec, str):
                    rec = {"recommendation_id": "REC-UNK", "statement": rec}
                stmt = rec.get("statement", "")
                if not any(w in stmt.lower() for w in ["cost", "price", "budget", "usd", "$"]):
                    filtered_recs.append(rec)
                else:
                    warnings.append(f"Recommendation '{rec.get('recommendation_id')}' redacted due to financial content limits for Operator role.")
            recommendations = filtered_recs

        # Auditor role constraints: no control instructions or command execution recommendation
        elif role == "auditor":
            filtered_recs = []
            control_words = ["change setpoint", "adjust", "override", "start", "stop", "reset", "calibrate", "turn off"]
            for rec in recommendations:
                if isinstance(rec, str):
                    rec = {"recommendation_id": "REC-UNK", "statement": rec}
                stmt = rec.get("statement", "")
                if not any(w in stmt.lower() for w in control_words):
                    filtered_recs.append(rec)
                else:
                    warnings.append(f"Recommendation '{rec.get('recommendation_id')}' redacted due to control command restriction for Auditor role.")
            recommendations = filtered_recs
            
        # 2. Widget authorization check
        visualizations = response_package.get("visualizations", {})
        panels = visualizations.get("panels", [])
        authorized_panels = []
        
        # Check authorization of panels/widgets
        for panel in panels:
            widget_type = panel.get("widget_type")
            # If it's a command panel or setpoint adjustment widget
            if widget_type in ["setpoint_slider", "command_button", "control_switch"]:
                if role != "manager":
                    warnings.append(f"Blocked panel '{panel.get('id')}' of type '{widget_type}' — role '{role}' is not authorized to interact with control components.")
                    continue
            authorized_panels.append(panel)
            
        visualizations["panels"] = authorized_panels
        response_package["answer"] = answer
        response_package["recommendations"] = recommendations
        response_package["visualizations"] = visualizations
        
        return {
            "valid": True,
            "response_package": response_package,
            "warnings": warnings
        }
