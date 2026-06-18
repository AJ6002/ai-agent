import logging
from assistant_api.reasoning.phase8.schemas import UILayout, SynthesisStrategy
from assistant_api.reasoning.phase8.visualization.planner import VisualizationPlanner

logger = logging.getLogger("advait_visualization_pipeline")

def run_visualization_pipeline(
    primary_intent: str,
    synthesis_strategy: SynthesisStrategy,
    grounded_context: dict,
    reasoning_package: dict,
    visualization_intent: str = "NONE"
) -> UILayout:
    """
    Visualization Pipeline Entry Point.
    Delegates to the dedicated VisualizationPlanner component.
    """
    logger.info("Visualization Pipeline: Delegating to VisualizationPlanner...")
    planner = VisualizationPlanner()
    return planner.plan(
        primary_intent=primary_intent,
        grounded_context=grounded_context,
        reasoning_package=reasoning_package,
        visualization_intent=visualization_intent
    )
