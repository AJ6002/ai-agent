import time
from typing import Dict, Tuple, Any, Optional

class TTLCache:
    """
    A lightweight, in-memory TTL Cache with automatic stale-entry purging.
    Ensures autocomplete requests do not spam downstream microservices.
    """
    def __init__(self, ttl_seconds: float = 30.0):
        self.ttl = ttl_seconds
        self.cache: Dict[Any, Tuple[float, Any]] = {}

    def get(self, key: Any) -> Optional[Any]:
        if key in self.cache:
            timestamp, value = self.cache[key]
            if time.time() - timestamp <= self.ttl:
                return value
            else:
                del self.cache[key]  # Clean up expired entry
        return None

    def set(self, key: Any, value: Any):
        self.cache[key] = (time.time(), value)

    def clear(self):
        self.cache.clear()
