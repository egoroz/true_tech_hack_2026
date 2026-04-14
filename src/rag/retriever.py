"""BM25-based RAG.

Sources:
- examples.json — full Lua snippets for common patterns (used as few-shot)
- lua_docs.json — concise per-API docs (string.*, math.*, table.*, Octapi-specific)

The retriever indexes BOTH and returns a mixed top-K that's formatted as a
single context block for the coder.
"""

import json
import logging
from pathlib import Path
from dataclasses import dataclass

from rank_bm25 import BM25Okapi

logger = logging.getLogger(__name__)

EXAMPLES_PATH = Path(__file__).parent / "examples.json"
LUA_DOCS_PATH = Path(__file__).parent / "lua_docs.json"


@dataclass
class RagDoc:
    kind: str           # "example" | "lua_doc"
    title: str
    body: str           # formatted body for the prompt
    tokens: list[str]   # cached BM25 tokens


class RAGRetriever:
    def __init__(self, examples_path: Path = EXAMPLES_PATH,
                 lua_docs_path: Path | None = None) -> None:
        """
        examples_path  — concrete code snippets (always loaded)
        lua_docs_path  — optional Lua API reference. DISABLED by default
                         because BM25 over generic docs adds noise more often
                         than it helps. Pass LUA_DOCS_PATH explicitly to enable.
        """
        self._docs: list[RagDoc] = []
        self._bm25: BM25Okapi | None = None
        self._load(examples_path, lua_docs_path)

    @staticmethod
    def _tokenize(text: str) -> list[str]:
        return text.lower().replace(",", " ").replace(".", " ").split()

    def _load(self, examples_path: Path, lua_docs_path: Path | None) -> None:
        if examples_path.exists():
            for item in json.loads(examples_path.read_text(encoding="utf-8")):
                desc = item.get("description", "")
                tags = item.get("tags", [])
                ctx = item.get("context_json")
                code = item.get("expected_code", "")
                body = f"--- Example: {desc} ---\n"
                if ctx:
                    body += f"Context (wf structure): {json.dumps(ctx, ensure_ascii=False)}\n"
                body += f"Correct Lua code:\n{code}\n"
                tokens = self._tokenize(desc + " " + " ".join(tags))
                self._docs.append(RagDoc(kind="example", title=desc, body=body, tokens=tokens))

        if lua_docs_path is not None and lua_docs_path.exists():
            for item in json.loads(lua_docs_path.read_text(encoding="utf-8")):
                topic = item.get("topic", "")
                sig = item.get("signature", "")
                desc = item.get("description", "")
                example = item.get("example", "")
                body = f"--- Lua API: {topic} ---\nSignature: {sig}\n{desc}\n"
                if example:
                    body += f"Example:\n{example}\n"
                tokens = self._tokenize(topic + " " + sig + " " + desc)
                self._docs.append(RagDoc(kind="lua_doc", title=topic, body=body, tokens=tokens))

        if self._docs:
            self._bm25 = BM25Okapi([d.tokens for d in self._docs])
            logger.info("RAG loaded %d docs (%d examples, %d lua docs)",
                        len(self._docs),
                        sum(1 for d in self._docs if d.kind == "example"),
                        sum(1 for d in self._docs if d.kind == "lua_doc"))

    def find_similar(self, query: str, top_k: int = 2) -> list[RagDoc]:
        """Return top-k docs, prioritising 'example' over 'lua_doc' on ties.

        Strategy: take the best-scoring 'example' first (if it scores > 0),
        then fill the rest from the global ranking. This way concrete code
        snippets always win over generic API references when both are
        relevant — and we still expose API docs when no example matches.
        """
        if not self._bm25 or not self._docs:
            return []
        query_tokens = self._tokenize(query)
        scores = self._bm25.get_scores(query_tokens)

        ranked = sorted(enumerate(scores), key=lambda x: x[1], reverse=True)
        positives = [(idx, s) for idx, s in ranked if s > 0]

        # First: best example
        best_example_idx = next(
            (idx for idx, _ in positives if self._docs[idx].kind == "example"),
            None,
        )
        out: list[RagDoc] = []
        used: set[int] = set()
        if best_example_idx is not None:
            out.append(self._docs[best_example_idx])
            used.add(best_example_idx)

        # Fill remaining from global ranking (skip already used)
        for idx, _ in positives:
            if len(out) >= top_k:
                break
            if idx in used:
                continue
            out.append(self._docs[idx])
            used.add(idx)
        return out

    def format_context(self, docs: list[RagDoc]) -> str:
        if not docs:
            return ""
        return "\n".join(d.body for d in docs)

    def get_context_for_query(self, query: str, top_k: int = 2) -> str:
        docs = self.find_similar(query, top_k=top_k)
        if docs:
            logger.info("RAG top-%d: %s", top_k, [f"{d.kind}:{d.title[:30]}" for d in docs])
        return self.format_context(docs)

    @property
    def size(self) -> int:
        return len(self._docs)
