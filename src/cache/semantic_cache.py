import logging

logger = logging.getLogger(__name__)

MAX_ENTRIES = 200

class SemanticCache:
    def __init__(self) -> None:
        self._exact: dict[str, str] = {}
        self._keys: list[str] = []

    @staticmethod
    def _normalize(text: str) -> str:
        return " ".join(text.lower().strip().split())

    def get(self, prompt: str) -> str | None:
        key = self._normalize(prompt)
        if key in self._exact:
            logger.info("Cache EXACT HIT: '%s'", prompt[:40])
            return self._exact[key]
        return None

    def put(self, prompt: str, code: str) -> None:
        key = self._normalize(prompt)
        if key in self._exact:
            return

        if len(self._keys) >= MAX_ENTRIES:
            oldest_key = self._keys.pop(0)
            self._exact.pop(oldest_key, None)
            logger.info("Cache evicted oldest entry")

        self._exact[key] = code
        self._keys.append(key)
        logger.info("Cache stored: '%s' (%d entries total)", prompt[:40], len(self._keys))

    @property
    def size(self) -> int:
        return len(self._keys)