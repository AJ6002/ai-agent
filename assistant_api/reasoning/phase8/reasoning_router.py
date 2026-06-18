from assistant_api.reasoning.phase8.schemas import SynthesisStrategy

def route_synthesis(
    strategy: SynthesisStrategy,
    grounded_context: dict,
    reasoning_package: dict
) -> str:
    """
    Decides whether the query synthesis requires LLM intervention or if it
    can be resolved deterministically (such as count/aggregation queries).
    """
    if strategy == SynthesisStrategy.AGGREGATION_SYNTHESIS:
        return "aggregation_direct"
        
    return "llm_synthesis"
