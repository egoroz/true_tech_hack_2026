import json
import logging
from typing import Any, Callable, Awaitable

from langgraph.graph import StateGraph, END

from src.pipeline.state import AgentState
from src.agents.analyst import run_analyst, build_clarification_code
from src.agents.coder import CODER_SYSTEM_PROMPT, build_coder_prompt, postprocess_code
from src.agents.qa_planner import run_qa_planner
from src.agents.reviewer import review_code, wrap_best_effort, SUCCESS, RETRY
from src.rag.retriever import RAGRetriever
from src.cache.semantic_cache import SemanticCache
from src.core.config import settings

logger = logging.getLogger(__name__)

LLMCall = Callable[[str, str], Awaitable[str]]


def build_pipeline(llm_call: LLMCall) -> Any:
    """
    Build the full agent pipeline as a LangGraph StateGraph.

    Args:
        llm_call: async function(system_prompt, user_prompt) -> str

    Returns:
        Compiled graph ready to .ainvoke()
    """
    rag = RAGRetriever()
    cache = SemanticCache()

    # --- Node functions (return only changed fields) ---

    async def cache_check(state: AgentState) -> dict:
        prompt = state["user_prompt"]
        cached = cache.get(prompt)
        if cached is not None:
            logger.info("[Cache] HIT for: %s", prompt[:60])
            return {"final_code": cached}
        logger.info("[Cache] MISS")
        return {}

    async def analyst_node(state: AgentState) -> dict:
        if state.get("final_code"):
            return {}

        logger.info("[Analyst] Analyzing: %s", state["user_prompt"][:60])
        try:
            result = await run_analyst(state["user_prompt"], llm_call)
        except Exception as e:
            logger.error("[Analyst] Error: %s, falling back to raw prompt", e)
            return {"clarification_needed": False, "technical_task": state["user_prompt"]}

        if result["clarification_needed"]:
            question = result["question"]
            code = build_clarification_code(question)
            logger.info("[Analyst] Clarification needed: %s", question)
            return {
                "clarification_needed": True,
                "clarification_question": question,
                "final_code": code,
            }

        return {
            "clarification_needed": False,
            "technical_task": result["technical_task"],
        }

    async def rag_node(state: AgentState) -> dict:
        if state.get("final_code"):
            return {}
        query = state.get("technical_task", state["user_prompt"])
        context = rag.get_context_for_query(query, top_k=2)
        logger.info("[RAG] Context: %d chars", len(context))
        return {"rag_context": context}

    async def qa_planner_node(state: AgentState) -> dict:
        if state.get("final_code"):
            return {}
        task = state.get("technical_task", state["user_prompt"])
        logger.info("[QA Planner] Generating test data...")
        try:
            input_mock, expected_output = await run_qa_planner(task, llm_call)
        except Exception as e:
            logger.error("[QA Planner] Error: %s, proceeding without test data", e)
            input_mock, expected_output = None, None
        return {
            "test_input_mock": input_mock or {},
            "test_expected_output": expected_output,
        }

    async def coder_node(state: AgentState) -> dict:
        if state.get("final_code"):
            return {}

        iteration = state.get("iterations_count", 0)
        task = state.get("technical_task", state["user_prompt"])
        rag_context = state.get("rag_context", "")
        errors = state.get("all_errors")

        test_data = ""
        if state.get("test_input_mock"):
            test_data = json.dumps(state["test_input_mock"], ensure_ascii=False, indent=2)

        prompt = build_coder_prompt(
            technical_task=task,
            rag_context=rag_context,
            test_data=test_data,
            previous_errors=errors if iteration > 0 else None,
        )

        logger.info("[Coder] Generating code, iteration %d...", iteration)
        try:
            raw = await llm_call(CODER_SYSTEM_PROMPT, prompt)
            code = postprocess_code(raw)
        except Exception as e:
            logger.error("[Coder] Error: %s", e)
            code = f"-- [ERROR] Code generation failed: {e}\nreturn nil"
        logger.info("[Coder] Generated %d chars", len(code))

        return {"generated_code": code}

    async def review_node(state: AgentState) -> dict:
        if state.get("final_code"):
            return {}

        code = state.get("generated_code", "")
        iteration = state.get("iterations_count", 0)
        mock_vars = state.get("test_input_mock") or None
        expected = state.get("test_expected_output")

        logger.info("[Reviewer] Reviewing, iteration %d...", iteration)
        decision, error, sandbox_result = review_code(
            code, iteration=iteration,
            mock_vars=mock_vars, expected_output=expected,
        )

        if decision == SUCCESS:
            logger.info("[Reviewer] ✓ ALL CHECKS PASSED")
            return {
                "final_code": code,
                "iterations_count": iteration + 1,
            }

        all_errors = list(state.get("all_errors") or [])
        all_errors.append(error)

        if decision == RETRY:
            logger.info("[Reviewer] ↻ RETRY: %s", error[:100])
            return {
                "all_errors": all_errors,
                "iterations_count": iteration + 1,
                "generated_code": "",
            }

        # BEST_EFFORT
        logger.warning("[Reviewer] ⚠ BEST EFFORT after %d iterations", iteration + 1)
        return {
            "final_code": wrap_best_effort(code, error),
            "all_errors": all_errors,
            "iterations_count": iteration + 1,
        }

    async def cache_store(state: AgentState) -> dict:
        code = state.get("final_code", "")
        is_clean = code and not code.startswith("-- [WARNING]") and not code.startswith("-- [SYSTEM CLARIFICATION]")
        if is_clean:
            cache.put(state["user_prompt"], code)
            logger.info("[Cache] Stored result")
        return {}

    # --- Routing ---

    def after_cache_check(state: AgentState) -> str:
        return "cache_store" if state.get("final_code") else "analyst"

    def after_analyst(state: AgentState) -> str:
        return "cache_store" if state.get("final_code") else "rag"

    def after_review(state: AgentState) -> str:
        return "cache_store" if state.get("final_code") else "coder"

    # --- Build graph ---

    graph = StateGraph(AgentState)

    graph.add_node("cache_check", cache_check)
    graph.add_node("analyst", analyst_node)
    graph.add_node("rag", rag_node)
    graph.add_node("qa_planner", qa_planner_node)
    graph.add_node("coder", coder_node)
    graph.add_node("review", review_node)
    graph.add_node("cache_store", cache_store)

    graph.set_entry_point("cache_check")

    graph.add_conditional_edges("cache_check", after_cache_check)
    graph.add_conditional_edges("analyst", after_analyst)
    graph.add_edge("rag", "qa_planner")
    graph.add_edge("qa_planner", "coder")
    graph.add_edge("coder", "review")
    graph.add_conditional_edges("review", after_review)
    graph.add_edge("cache_store", END)

    return graph.compile()
