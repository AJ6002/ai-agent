from typing import Dict, Any

class DeliveryPackager:
    """
    Serializes output payload under versioned packaging contracts (e.g. response_version = '1.0').
    """
    def package(self, composed_response: Dict[str, Any], status: str, warnings: list) -> dict:
        return {
            "response_version": "1.0",
            "status": status,  # "success", "partial_success", "error"
            "warnings": warnings,
            "payload": composed_response
        }
