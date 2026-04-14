import uuid
import logging
from dataclasses import dataclass, field
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)

MAX_HISTORY = 5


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
        if len(self.turns) > MAX_HISTORY:
            self.turns = self.turns[-MAX_HISTORY:]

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
    def __init__(self, max_sessions: int = 200):
        self._sessions: dict[str, Session] = {}
        self._max_sessions = max_sessions

    def get_or_create(self, session_id: str | None) -> Session:
        # Explicit session_id provided — use it
        if session_id and session_id in self._sessions:
            return self._sessions[session_id]
        # No session_id — reuse the last active session if exists
        if not session_id and self._sessions:
            last_key = list(self._sessions)[-1]
            return self._sessions[last_key]
        # Create new
        new_id = session_id or uuid.uuid4().hex[:12]
        session = Session(id=new_id)
        if len(self._sessions) >= self._max_sessions:
            oldest_key = next(iter(self._sessions))
            del self._sessions[oldest_key]
        self._sessions[new_id] = session
        logger.info("Session created: %s", new_id)
        return session
