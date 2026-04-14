"""LangGraph pipeline.

Flow:
  analyst → (clarification?) → END
         → rag → qa_planner → coder → review
                                      ↓
                              ┌───────┴───────┐
                              SUCCESS → END
                              RETRY (security/syntax/runtime) → coder
                              RETRY_LOGIC (output mismatch) → coder
                              BEST_EFFORT → END (with warning wrapper)

Notes:
- generated_code is NEVER cleared between retries: the coder receives both
  "previous code" and "errors" so it can fix the actual code, not start over.
- No semantic cache here (was useless: only exact-match).
- TOO_LONG hint is appended to errors when the previous code was truncated.
"""

import json
import logging
from typing import Any, Callable, Awaitable
from langgraph.graph import StateGraph, END

from src.pipeline.state import AgentState
from src.agents.analyst import run_analyst, build_clarification_code
from src.agents.coder import (
    CODER_SYSTEM_PROMPT,
    build_coder_prompt,
    postprocess_code,
    is_truncated,
    TOO_LONG_HINT,
)
from src.agents.qa_planner import run_qa_planner
from src.agents.reviewer import (
    review_code, wrap_best_effort,
    SUCCESS, RETRY, RETRY_LOGIC, BEST_EFFORT,
)
from src.rag.retriever import RAGRetriever
from src.utils.context_limit import trim
from src.core.config import settings

logger = logging.getLogger(__name__)
LLMCall = Callable[[str, str], Awaitable[str]]


def build_pipeline(llm_call: LLMCall) -> Any:
    rag = RAGRetriever()

    # ---------------- nodes ----------------

    async def analyst_node(state: AgentState) -> dict:
        logger.info("[Analyst] Analyzing: %s", state["user_prompt"][:60])
        result = await run_analyst(
            state["user_prompt"],
            state.get("input_context") or {},
            llm_call,
            chat_history=state.get("chat_history", ""),
        )
        if result.get("clarification_needed"):
            question = result["question"]
            logger.info("[Analyst] Clarification needed: %s", question)
            return {
                "clarification_needed": True,
                "clarification_question": question,
                "final_code": build_clarification_code(question),
            }
        return {
            "clarification_needed": False,
            "technical_task": result["technical_task"],
        }

    async def rag_node(state: AgentState) -> dict:
        if state.get("final_code"):
            return {}
        query = state.get("technical_task", state["user_prompt"])
        context = rag.get_context_for_query(query, top_k=settings.rag_top_k)
        context = trim(context, settings.max_rag_context_chars)
        logger.info("[RAG] Context: %d chars", len(context))
        return {"rag_context": context}

    async def qa_planner_node(state: AgentState) -> dict:
        if state.get("final_code"):
            return {}
        task = state.get("technical_task", state["user_prompt"])
        rag_ctx = state.get("rag_context", "")
        logger.info("[QA Planner] Generating test data...")
        try:
            input_mock, expected_output = await run_qa_planner(task, rag_ctx, llm_call)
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
        logic_iter = state.get("logic_iterations_count", 0)
        task = state.get("technical_task", state["user_prompt"])
        rag_context = state.get("rag_context", "")
        previous_code = state.get("generated_code", "")
        errors = state.get("all_errors") or []

        # Test data — fall back to user-provided context if QA Planner failed
        test_data = ""
        if state.get("test_input_mock"):
            test_data = json.dumps(state["test_input_mock"], ensure_ascii=False, indent=2)
        elif state.get("input_context"):
            test_data = json.dumps({"wf": {"vars": state["input_context"]}}, ensure_ascii=False, indent=2)

        # If previous code looks truncated → add the TOO_LONG hint to errors
        if previous_code and is_truncated(previous_code):
            errors = list(errors) + [TOO_LONG_HINT]

        # On security/syntax/runtime retry — show previous code so model can fix it.
        # On logic-only retry (output mismatch) — DON'T show previous code: it
        # was syntactically/semantically fine, the issue is logic. Just show error
        # so the model rewrites differently.
        show_prev_code = iteration > 0 and previous_code
        prompt = build_coder_prompt(
            technical_task=task,
            rag_context=rag_context,
            test_data=test_data,
            chat_history=state.get("chat_history", ""),
            previous_errors=errors if (iteration + logic_iter) > 0 else None,
            previous_code=previous_code if show_prev_code else "",
        )

        logger.info("[Coder] iter=%d logic_iter=%d Generating...", iteration, logic_iter)
        try:
            raw = await llm_call(CODER_SYSTEM_PROMPT, prompt)
            code = postprocess_code(raw)
        except Exception as e:
            logger.error("[Coder] LLM error: %s", e)
            # Fall back to previous code if any, otherwise a stub
            code = previous_code or f"-- [ERROR] Code generation failed: {e}\nreturn nil"

        logger.info("[Coder] Generated %d chars", len(code))
        return {"generated_code": code}

    async def review_node(state: AgentState) -> dict:
        if state.get("final_code"):
            return {}

        code = state.get("generated_code", "")
        iteration = state.get("iterations_count", 0)
        logic_iter = state.get("logic_iterations_count", 0)
        mock_vars = state.get("test_input_mock") or None
        expected = state.get("test_expected_output")

        logger.info("[Reviewer] Reviewing iter=%d logic_iter=%d...", iteration, logic_iter)
        decision, error, _ = review_code(
            code,
            iteration=iteration,
            logic_iteration=logic_iter,
            mock_vars=mock_vars,
            expected_output=expected,
        )

        if decision == SUCCESS:
            logger.info("[Reviewer] ✓ ALL CHECKS PASSED")
            return {"final_code": code}

        if decision == BEST_EFFORT:
            logger.warning("[Reviewer] ⚠ BEST EFFORT — returning code with warning")
            return {"final_code": wrap_best_effort(code, error)}

        # RETRY paths — keep generated_code intact!
        all_errors = list(state.get("all_errors") or [])
        all_errors.append(error)

        if decision == RETRY:
            logger.info("[Reviewer] ↻ RETRY (security/syntax/runtime): %s", error[:100])
            return {
                "all_errors": all_errors,
                "iterations_count": iteration + 1,
                # generated_code intentionally NOT cleared
            }

        if decision == RETRY_LOGIC:
            logger.info("[Reviewer] ↻ RETRY_LOGIC (output mismatch): %s", error[:100])
            return {
                "all_errors": all_errors,
                "logic_iterations_count": logic_iter + 1,
                # generated_code intentionally NOT cleared
            }

        # safety net
        return {"final_code": wrap_best_effort(code, error or "unknown")}

    # ---------------- routing ----------------

    def after_analyst(state: AgentState) -> str:
        return END if state.get("final_code") else "rag"

    def after_review(state: AgentState) -> str:
        return END if state.get("final_code") else "coder"

    # ---------------- graph ----------------

    graph = StateGraph(AgentState)
    graph.add_node("analyst", analyst_node)
    graph.add_node("rag", rag_node)
    graph.add_node("qa_planner", qa_planner_node)
    graph.add_node("coder", coder_node)
    graph.add_node("review", review_node)

    graph.set_entry_point("analyst")
    graph.add_conditional_edges("analyst", after_analyst, {"rag": "rag", END: END})
    graph.add_edge("rag", "qa_planner")
    graph.add_edge("qa_planner", "coder")
    graph.add_edge("coder", "review")
    graph.add_conditional_edges("review", after_review, {"coder": "coder", END: END})

    return graph.compile()
