import logging
from typing import Dict, Any, List

logger = logging.getLogger("advait_grounding_validators")

def validate_agent_results(results: Dict[str, Any], status: Dict[str, Any]) -> List[Dict[str, Any]]:
    """
    Validates the integrity of retrieved agent outputs.
    Returns a list of validation warnings/errors.
    """
    validation_errors = []
    
    for agent, stat in status.items():
        if stat == "failed":
            validation_errors.append({
                "agent": agent,
                "error": "Agent execution failed"
            })
            continue
            
        data = results.get(agent)
        if not data:
            validation_errors.append({
                "agent": agent,
                "error": "Missing agent data payload despite success status"
            })
            continue
            
        # Basic schema key checks per agent
        if agent == "alarm_agent":
            if "alarms" not in data:
                validation_errors.append({"agent": agent, "error": "Missing 'alarms' key in payload"})
        elif agent == "trend_agent":
            if "trends" not in data:
                validation_errors.append({"agent": agent, "error": "Missing 'trends' key in payload"})
        elif agent == "document_agent":
            if "documents" not in data:
                validation_errors.append({"agent": agent, "error": "Missing 'documents' key in payload"})
        elif agent == "failure_agent":
            if "failures" not in data:
                validation_errors.append({"agent": agent, "error": "Missing 'failures' key in payload"})
        elif agent == "asset_agent":
            if "assets" not in data:
                validation_errors.append({"agent": agent, "error": "Missing 'assets' key in payload"})
        elif agent == "maintenance_agent":
            if "work_orders" not in data:
                validation_errors.append({"agent": agent, "error": "Missing 'work_orders' key in payload"})
                
    return validation_errors
