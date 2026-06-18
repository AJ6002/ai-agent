import abc
import time
import asyncio
import logging
from typing import Dict, Any, List
from assistant_api.agents.schemas import AgentExecutionResult

logger = logging.getLogger("advait_agent_execution")

class BaseAgent(abc.ABC):
    """
    Abstract base class for all retrieval agents. Handles timing, logging,
    automatic retries, and errors to return a standardized AgentExecutionResult.
    """
    def __init__(self, name: str):
        self.name = name

    @classmethod
    def build_payload(cls, state: dict) -> dict:
        """
        Encapsulates extracting and transforming global StateGraph inputs
        into parameters required by this agent. Override in subclasses.
        """
        return {}

    @abc.abstractmethod
    async def _execute(self, params: dict) -> Dict[str, Any]:
        """
        Concrete retrieval logic. Must be overridden by subclasses.
        Returns a dict matching the corresponding evidence Pydantic schema.
        """
        pass

    async def execute(self, params: dict) -> AgentExecutionResult:
        start_time = time.perf_counter()
        retries = 2
        errors = []
        data = {}
        success = False
        source_count = 0

        for attempt in range(retries + 1):
            try:
                if attempt > 0:
                    logger.warning(f"[{self.name}] Retrying execution. Attempt {attempt} of {retries}.")
                
                # Execute concrete retrieval logic
                data = await self._execute(params)
                
                # Infer source_count from the evidence dictionary structure
                if isinstance(data, dict):
                    if "alarms" in data and isinstance(data["alarms"], list):
                        source_count = len(data["alarms"])
                    elif "trends" in data and isinstance(data["trends"], dict):
                        source_count = len(data["trends"])
                    elif "documents" in data and isinstance(data["documents"], list):
                        source_count = len(data["documents"])
                    elif "failures" in data and isinstance(data["failures"], list):
                        source_count = len(data["failures"])
                    elif "asset_id" in data:
                        source_count = 1
                    else:
                        source_count = len(data)
                
                success = True
                break
            except Exception as e:
                err_msg = f"Attempt {attempt} failed: {str(e)}"
                logger.error(f"[{self.name}] {err_msg}")
                errors.append(err_msg)
                
                if attempt < retries:
                    # Exponential backoff (0.1s, 0.2s)
                    backoff = 0.1 * (2 ** (attempt - 1)) if attempt > 0 else 0.1
                    await asyncio.sleep(backoff)

        end_time = time.perf_counter()
        execution_time_ms = round((end_time - start_time) * 1000.0, 2)

        return AgentExecutionResult(
            agent=self.name,
            success=success,
            execution_time_ms=execution_time_ms,
            source_count=source_count,
            data=data if success else {},
            errors=errors
        )
