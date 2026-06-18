from assistant_api.agents.asset_agent import AssetAgent
from assistant_api.agents.alarm_agent import AlarmAgent
from assistant_api.agents.trend_agent import TrendAgent
from assistant_api.agents.document_agent import DocumentAgent
from assistant_api.agents.failure_agent import FailureAgent
from assistant_api.agents.maintenance_agent import MaintenanceAgent

# Registry mapping agent name string identifiers to their concrete class types
AGENT_REGISTRY = {
    "asset_agent": AssetAgent,
    "alarm_agent": AlarmAgent,
    "trend_agent": TrendAgent,
    "document_agent": DocumentAgent,
    "failure_agent": FailureAgent,
    "maintenance_agent": MaintenanceAgent
}
