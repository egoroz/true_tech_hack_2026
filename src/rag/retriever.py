import json
import logging
from pathlib import Path
from dataclasses import dataclass

from rank_bm25 import BM25Okapi

logger = logging.getLogger(__name__)

EXAMPLES_PATH = Path(__file__).parent / "examples.json"


@dataclass
class Example:
    id: int
    description: str
    tags: list[str]
    context_json: dict | None
    expected_code: str
    expected_json_wrapper: str | None


class RAGRetriever:
    def __init__(self, examples_path: Path = EXAMPLES_PATH):
        self._examples: list[Example] = []
        self._corpus: list[list[str]] = []
        self._bm25: BM25Okapi | None = None
        self._load(examples_path)

    def _load(self, path: Path) -> None:
        raw = json.loads(path.read_text(encoding="utf-8"))
        for item in raw:
            self._examples.append(Example(
                id=item["id"],
                description=item["description"],
                tags=item.get("tags", []),
                context_json=item.get("context_json"),
                expected_code=item["expected_code"],
                expected_json_wrapper=item.get("expected_json_wrapper"),
            ))
        self._corpus = [self._tokenize(ex) for ex in self._examples]
        self._bm25 = BM25Okapi(self._corpus)
        logger.info("RAG loaded %d examples", len(self._examples))

    @staticmethod
    def _tokenize_text(text: str) -> list[str]:
        return text.lower().replace(",", " ").replace(".", " ").split()

    def _tokenize(self, ex: Example) -> list[str]:
        text = ex.description
        for tag in ex.tags:
            text += " " + tag
        return self._tokenize_text(text)

    def find_similar(self, query: str, top_k: int = 2) -> list[Example]:
        if not self._bm25 or not self._examples:
            return []
        query_tokens = self._tokenize_text(query)
        scores = self._bm25.get_scores(query_tokens)
        ranked = sorted(
            enumerate(scores),
            key=lambda x: x[1],
            reverse=True,
        )
        results = []
        for idx, score in ranked[:top_k]:
            if score > 0:
                results.append(self._examples[idx])
        return results

    def format_context(self, examples: list[Example]) -> str:
        if not examples:
            return ""
        parts = []
        for ex in examples:
            block = f"--- Example: {ex.description} ---\n"
            if ex.context_json:
                block += f"Context (wf structure): {json.dumps(ex.context_json, ensure_ascii=False)}\n"
            block += f"Correct Lua code:\n{ex.expected_code}\n"
            parts.append(block)
        return "\n".join(parts)

    def get_context_for_query(self, query: str, top_k: int = 2) -> str:
        examples = self.find_similar(query, top_k=top_k)
        if examples:
            logger.info(
                "RAG found %d examples: %s",
                len(examples),
                [ex.description[:50] for ex in examples],
            )
        return self.format_context(examples)

    @property
    def examples(self) -> list[Example]:
        return list(self._examples)
