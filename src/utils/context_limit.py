"""Context-length tracking utilities.

We have a hard limit (MAX_TOTAL_PROMPT_CHARS) on the entire user-prompt
sent to the LLM. Each prompt section has its own soft cap. If the total
overflows, we proportionally trim sections to fit, prioritising:

  task > test_data > previous_errors > rag_context > chat_history

(task and test_data are always kept fully if possible; RAG/history are
the first to be sacrificed.)
"""

import logging
from src.core.config import settings

logger = logging.getLogger(__name__)


def trim(text: str, max_chars: int, marker: str = "\n... [trimmed]") -> str:
    """Trim text to max_chars characters, adding a marker."""
    if not text or len(text) <= max_chars:
        return text
    keep = max_chars - len(marker)
    if keep <= 0:
        return text[:max_chars]
    return text[:keep] + marker


def fit_prompt_sections(sections: dict[str, str]) -> dict[str, str]:
    """
    Given a dict of section name -> text, ensure the joined total
    fits under settings.max_total_prompt_chars by trimming low-priority
    sections first.

    Sections are joined with double newlines for length estimation.
    Modifies-and-returns a new dict.
    """
    priority_order = [
        "chat_history",
        "rag_context",
        "previous_errors",
        "test_data",
        "context_data",
        "task",
    ]
    out = dict(sections)
    cap = settings.max_total_prompt_chars
    sep_overhead = max(0, (len(out) - 1) * 2)

    def _total() -> int:
        return sum(len(v) for v in out.values()) + sep_overhead

    for key in priority_order:
        if _total() <= cap:
            break
        if key not in out or not out[key]:
            continue
        excess = _total() - cap
        new_len = max(100, len(out[key]) - excess - 50)
        if new_len < len(out[key]):
            logger.info("Context trim: '%s' %d → %d chars", key, len(out[key]), new_len)
            out[key] = trim(out[key], new_len)

    if _total() > cap:
        logger.warning("Context still over budget after trimming: %d > %d", _total(), cap)

    return out
