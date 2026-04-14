import uuid
import logging
from collections import OrderedDict
from dataclasses import dataclass, field
from typing import Any, Dict, Optional

from src.core.config import settings

logger = logging.getLogger(__name__)


@dataclass
class Turn:
    user_prompt: str
    user_context: Optional[Dict[str, Any]]
    assistant_code: str
    is_clarification: bool


@dataclass
class Session:
    id: str
    turns: list = field(default_factory=list)

    def add_turn(self, turn: Turn) -> None:
        self.turns.append(turn)
        if len(self.turns) > settings.max_history_turns:
            self.turns = self.turns[-settings.max_history_turns:]

    def format_history_for_prompt(self) -> str:
        if not self.turns:
            return ""
        parts = []
        for t in self.turns:
            parts.append(f"User: {t.user_prompt}")
            if t.is_clarification:
                parts.append(f"System (clarification): {t.assistant_code}")
            else:
                parts.append(f"System (code): {t.assistant_code[:200]}")
        return "\n".join(parts)


class SessionStore:
    """FIFO queue of sessions: when capacity is exceeded, the oldest
    session is dropped (pop_front), the newest goes to the back (push_back).
    Insertion order is preserved by OrderedDict.
    """

    def __init__(self) -> None:
        self._sessions: "OrderedDict[str, Session]" = OrderedDict()

    @property
    def max_size(self) -> int:
        return settings.max_sessions

    def get_or_create(self, session_id: str | None) -> Session:
        # Explicit session_id provided — always use it (even if it doesn't exist yet)
        if session_id and session_id in self._sessions:
            return self._sessions[session_id]

        # No session_id given: continue last session ONLY if it ended with a
        # clarification (user is expected to answer it). Otherwise start fresh
        # so an unrelated next request doesn't drag old context.
        if not session_id and self._sessions:
            last_key = next(reversed(self._sessions))
            last = self._sessions[last_key]
            if last.turns and last.turns[-1].is_clarification:
                return last

        # Create new session
        new_id = session_id or uuid.uuid4().hex[:12]
        session = Session(id=new_id)
        self._sessions[new_id] = session
        while len(self._sessions) > self.max_size:
            evicted_id, _ = self._sessions.popitem(last=False)
            logger.info("Session FIFO evict (oldest): %s", evicted_id)
        logger.info("Session created: %s (size=%d/%d)", new_id, len(self._sessions), self.max_size)
        return session
