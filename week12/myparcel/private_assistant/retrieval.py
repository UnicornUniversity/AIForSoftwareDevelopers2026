"""Small deterministic retrieval layer over local passages."""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

from .documents import Passage

RRF_K = 60
VECTOR_CANDIDATES = 10


class VectorSearchError(RuntimeError):
    """Raised when the vector backend cannot rank passages."""


class VectorSearcher(Protocol):
    """Ranks passages semantically and returns passage keys in rank order."""

    def rank(
        self, passages: Sequence[Passage], question: str, limit: int
    ) -> list[str]: ...


def passage_key(passage: Passage) -> str:
    return f"{passage.source}#{passage.locator}"

_STOPWORDS = frozenset(
    {
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "by",
        "for",
        "from",
        "has",
        "have",
        "how",
        "in",
        "is",
        "it",
        "of",
        "on",
        "or",
        "our",
        "that",
        "the",
        "their",
        "this",
        "to",
        "was",
        "were",
        "what",
        "when",
        "where",
        "which",
        "who",
        "with",
        "does",
        "do",
        "can",
        "could",
        "should",
        "would",
        "tell",
        "me",
        "about",
    }
)


def normalize_token(token: str) -> str:
    lowered = token.casefold()
    if len(lowered) > 4 and lowered.endswith("s") and not lowered.endswith("ss"):
        return lowered[:-1]
    return lowered


def tokenize(text: str) -> list[str]:
    return [
        normalize_token(token)
        for token in re.findall(r"[^\W_]+", text, flags=re.UNICODE)
        if token.casefold() not in _STOPWORDS and len(token) > 1
    ]


def score(query_tokens: list[str], passage: Passage) -> int:
    if not query_tokens:
        return 0
    text_tokens = Counter(tokenize(f"{passage.source} {passage.locator} {passage.text}"))
    unique = set(query_tokens)
    keyword_score = sum(2 for token in unique if text_tokens[token])
    phrase_score = 0
    compact_query = " ".join(query_tokens)
    compact_text = " ".join(tokenize(passage.text))
    if compact_query and compact_query in compact_text:
        phrase_score += 5
    return keyword_score + phrase_score


@dataclass(frozen=True)
class Retrieved:
    passage: Passage
    score: float


def keyword_ranked(passages: Sequence[Passage], question: str) -> list[tuple[Passage, int]]:
    """Keyword-ranked passages with a positive score, best first."""
    query_tokens = tokenize(question)
    ranked: list[tuple[Passage, int]] = []
    for passage in passages:
        value = score(query_tokens, passage)
        if value > 0:
            ranked.append((passage, value))
    ranked.sort(key=lambda item: (-item[1], item[0].source, item[0].locator))
    return ranked


def search(passages: list[Passage], question: str, limit: int = 4) -> list[Retrieved]:
    return [
        Retrieved(passage=passage, score=float(value))
        for passage, value in keyword_ranked(passages, question)[:limit]
    ]


def rrf_fuse(
    rankings: Sequence[Sequence[str]], k: int = RRF_K
) -> list[tuple[str, float]]:
    """Reciprocal Rank Fusion over ranked key lists.

    Duplicate keys inside one ranking are ignored so a single result can only
    contribute once per ranking. Ties are broken by the key for determinism.
    """
    if k <= 0:
        raise ValueError("RRF k must be positive.")
    scores: dict[str, float] = {}
    for ranking in rankings:
        seen: set[str] = set()
        position = 0
        for key in ranking:
            if key in seen:
                continue
            seen.add(key)
            position += 1
            scores[key] = scores.get(key, 0.0) + 1.0 / (k + position)
    return sorted(scores.items(), key=lambda item: (-item[1], item[0]))


def hybrid_search(
    passages: Sequence[Passage],
    question: str,
    limit: int = 4,
    *,
    vector_searcher: VectorSearcher | None = None,
    vector_candidates: int = VECTOR_CANDIDATES,
) -> list[Retrieved]:
    """Combine keyword and vector rankings with RRF.

    When no vector searcher is configured, or it raises, the result is exactly
    the keyword-only ``search()`` behaviour so the assistant keeps working
    offline without an embedding model.
    """
    if limit <= 0:
        return []
    by_key: dict[str, Passage] = {}
    for passage in passages:
        by_key.setdefault(passage_key(passage), passage)

    keyword_hits = keyword_ranked(passages, question)
    keyword_keys = [passage_key(passage) for passage, _ in keyword_hits]

    vector_keys: list[str] = []
    if vector_searcher is not None:
        try:
            raw_keys = vector_searcher.rank(
                passages, question, limit=max(vector_candidates, 1)
            )
        except Exception:  # noqa: BLE001 - any vector failure degrades to keyword search
            raw_keys = []
        for key in raw_keys:
            if key in by_key and key not in vector_keys:
                vector_keys.append(key)

    if not vector_keys:
        return [
            Retrieved(passage=passage, score=float(value))
            for passage, value in keyword_hits[:limit]
        ]

    fused = rrf_fuse([keyword_keys, vector_keys])
    results: list[Retrieved] = []
    for key, fused_score in fused:
        passage = by_key.get(key)
        if passage is None:
            continue
        results.append(Retrieved(passage=passage, score=fused_score))
        if len(results) >= limit:
            break
    return results


def best_sentences(passage: Passage, question: str, limit: int = 2) -> list[str]:
    """Extract query-relevant sentences for the deterministic fallback."""
    query_tokens = set(tokenize(question))
    sentences = [
        sentence.strip()
        for sentence in re.split(r"(?<=[.!?])\s+|\n+", passage.text)
        if sentence.strip()
    ]
    scored: list[tuple[int, int, str]] = []
    for index, sentence in enumerate(sentences):
        overlap = len(query_tokens & set(tokenize(sentence)))
        if overlap:
            scored.append((overlap, -index, sentence))
    scored.sort(reverse=True)
    chosen = [sentence for _, _, sentence in scored[:limit]]
    if not chosen:
        chosen = sentences[:limit]
    return chosen
