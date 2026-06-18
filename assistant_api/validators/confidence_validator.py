import copy
from typing import Dict, Any, List

class ConfidenceValidator:
    """
    Enforces confidence threshold gating. If reasoning confidence falls below 0.60,
    strips recommendation items and prompts clarification follow-ups.
    """
    def validate(self, response_package: Dict[str, Any], confidence: float) -> dict:
        response_package = copy.deepcopy(response_package)
        warnings = []

        recommendations = response_package.get("recommendations", [])
        
        if confidence < 0.60:
            if recommendations:
                warnings.append(f"Gated recommendations: overall confidence ({confidence:.2f}) is below the 0.60 threshold. Stripped recommendations block.")
                response_package["recommendations"] = []
                
            # Add clarifying/warning message to answer
            answer = response_package.get("answer", "")
            if answer and "Low Confidence Warning" not in answer:
                low_conf_msg = "\n\n*(Caution: The diagnostic reasoning confidence is low due to limited or conflicting telemetry. Please verify sensor calibration before taking actions.)*"
                response_package["answer"] = answer + low_conf_msg
                
            # Suggest follow-up question
            follow_ups = response_package.get("follow_up_questions", [])
            clarifying_question = "Would you like me to fetch additional sensor parameters or check the device calibration SOP?"
            if clarifying_question not in follow_ups:
                follow_ups.append(clarifying_question)
            response_package["follow_up_questions"] = follow_ups
            
        return {
            "valid": True,
            "response_package": response_package,
            "warnings": warnings
        }
