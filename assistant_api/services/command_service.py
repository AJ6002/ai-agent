import logging
from typing import List, Dict, Any

from assistant_api.config import SERVICE_NAME

logger = logging.getLogger(SERVICE_NAME)

# Configuration-driven command capability permissions and descriptors
COMMANDS_CONFIG = {
    "/alarm": {
        "capabilities": ["can_view_alarms"],
        "description": "View active and historic system alarms"
    },
    "/alarms": {
        "capabilities": ["can_view_alarms"],
        "description": "View active and historic system alarms"
    },
    "/trend": {
        "capabilities": ["can_view_trends"],
        "description": "Plot and analyze historian telemetry trends"
    },
    "/trends": {
        "capabilities": ["can_view_trends"],
        "description": "Plot and analyze historian telemetry trends"
    },
    "/doc": {
        "capabilities": ["can_view_documents"],
        "description": "Lookup standard operating procedures (SOPs)"
    },
    "/docs": {
        "capabilities": ["can_view_documents"],
        "description": "Lookup standard operating procedures (SOPs)"
    },
    "/report": {
        "capabilities": ["can_view_reports"],
        "description": "View shift logs and handover reports"
    },
    "/reports": {
        "capabilities": ["can_view_reports"],
        "description": "View shift logs and handover reports"
    }
}

class CommandService:
    """
    Service layer providing filtered, descriptive lists of slash commands
    based on the active user's capability context.
    """
    @staticmethod
    def get_available_commands(permissions: Dict[str, bool], user_id: str, role: str) -> List[Dict[str, str]]:
        allowed = []
        for cmd, config in COMMANDS_CONFIG.items():
            # Check if user has ALL required capabilities for this command
            req_caps = config["capabilities"]
            has_access = all(permissions.get(cap, False) for cap in req_caps)
            
            if has_access:
                allowed.append({
                    "command": cmd,
                    "description": config["description"]
                })
                
        logger.info(
            "AUDIT_LOG | user=%s | role=%s | action=command_lookup | status=success | count=%d",
            user_id, role, len(allowed)
        )
        return allowed
