import json
import logging
from typing import Any

logger = logging.getLogger(__name__)


def parse_llm_json(raw: str, required_key: str | None = None) -> dict[str, Any] | None:
    """
    Parse JSON from LLM response, handling markdown fences and prose.

    Args:
        raw: raw LLM response string
        required_key: if set, parsed dict must contain this key to be valid

    Returns:
        Parsed dict or None if parsing failed
    """
    text = raw.strip()

    for attempt_text in _json_candidates(text):
        try:
            result = json.loads(attempt_text)
            if isinstance(result, dict):
                if required_key is None or required_key in result:
                    return result
        except (json.JSONDecodeError, ValueError):
            continue

    logger.warning("Failed to parse LLM JSON (required_key=%s): %s", required_key, text[:200])
    return None


def _json_candidates(text: str):
    """Yield candidate strings that might be valid JSON."""
    # 1. Direct parse
    yield text

    # 2. Strip markdown fences
    if "```" in text:
        lines = text.split("\n")
        json_lines = []
        inside = False
        for line in lines:
            if line.strip().startswith("```"):
                inside = not inside
                continue
            if inside:
                json_lines.append(line)
        fenced = "\n".join(json_lines).strip()
        if fenced:
            yield fenced

    # 3. Find outermost { ... }
    start = text.find("{")
    end = text.rfind("}") + 1
    if start >= 0 and end > start:
        yield text[start:end]
