import logging
from rank_bm25 import BM25Okapi

logger = logging.getLogger(__name__)

SIMILARITY_THRESHOLD = 0.9
MAX_ENTRIES = 200


class SemanticCache:
    """
    In-memory cache for generated Lua code.
    Uses BM25 similarity to find matches for semantically similar prompts.
    """

    def __init__(self) -> None:
        self._entries: list[tuple[str, list[str], str]] = []  # (prompt, tokens, code)
        self._exact: dict[str, str] = {}  # normalized prompt -> code
        self._bm25: BM25Okapi | None = None

    @staticmethod
    def _tokenize(text: str) -> list[str]:
        return text.lower().replace(",", " ").replace(".", " ").split()

    def _rebuild_index(self) -> None:
        if self._entries:
            corpus = [tokens for _, tokens, _ in self._entries]
            self._bm25 = BM25Okapi(corpus)
        else:
            self._bm25 = None

    def get(self, prompt: str) -> str | None:
        # Exact match first
        key = prompt.strip().lower()
        if key in self._exact:
            logger.info("Cache EXACT HIT: '%s'", prompt[:40])
            return self._exact[key]

        if not self._entries or not self._bm25:
            return None

        tokens = self._tokenize(prompt)
        scores = self._bm25.get_scores(tokens)

        best_idx = max(range(len(scores)), key=lambda i: scores[i])
        best_score = scores[best_idx]

        if best_score >= SIMILARITY_THRESHOLD:
            cached_prompt, _, code = self._entries[best_idx]
            logger.info(
                "Cache HIT (score=%.2f): '%s' matched '%s'",
                best_score,
                prompt[:40],
                cached_prompt[:40],
            )
            return code

        return None

    def put(self, prompt: str, code: str) -> None:
        if len(self._entries) >= MAX_ENTRIES:
            evicted = self._entries.pop(0)
            old_key = evicted[0].strip().lower()
            self._exact.pop(old_key, None)
            logger.info("Cache evicted oldest entry (max=%d)", MAX_ENTRIES)

        key = prompt.strip().lower()
        self._exact[key] = code
        tokens = self._tokenize(prompt)
        self._entries.append((prompt, tokens, code))
        self._rebuild_index()
        logger.info("Cache stored: '%s' (%d entries total)", prompt[:40], len(self._entries))

    @property
    def size(self) -> int:
        return len(self._entries)
