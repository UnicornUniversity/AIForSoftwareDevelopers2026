"""Retrieval evaluation: keyword baseline vs hybrid RRF over local fixtures.

Run from the project root:

    .\\private_assistant\\.venv\\Scripts\\python.exe -m private_assistant.eval.rag_eval --compare

Metrics: hit@k (any expected locator in the top k), MRR over positive
questions, and the share of negative questions that return no passages at all.
If the embedding model or Chroma is unavailable the hybrid path degrades to
keyword search and the two rows match.
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from ..config import ConfigurationError, Settings
from ..documents import Passage, load_passages
from ..retrieval import VectorSearcher, hybrid_search, passage_key, search
from ..vector_index import build_default_searcher

QUESTIONS_PATH = Path(__file__).with_name("questions.json")
DEFAULT_LIMIT = 3


def load_questions(path: Path = QUESTIONS_PATH) -> list[dict[str, Any]]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError("The evaluation questions file must contain a JSON list.")
    questions: list[dict[str, Any]] = []
    for index, item in enumerate(data, start=1):
        if not isinstance(item, dict):
            raise ValueError(f"Question #{index} must be an object.")
        question = item.get("question")
        expected = item.get("expected")
        if not isinstance(question, str) or not question.strip():
            raise ValueError(f"Question #{index} has no question text.")
        if not isinstance(expected, list) or not all(
            isinstance(value, str) and value for value in expected
        ):
            raise ValueError(f"Question #{index} must have a list of expected locators.")
        questions.append({"question": question.strip(), "expected": list(expected)})
    return questions


def evaluate(
    questions: Sequence[dict[str, Any]],
    passages: Sequence[Passage],
    *,
    searcher: VectorSearcher | None,
    hybrid: bool,
    limit: int = DEFAULT_LIMIT,
) -> dict[str, Any]:
    if limit <= 0:
        raise ValueError("limit must be positive.")
    details: list[dict[str, Any]] = []
    hits = 0
    reciprocal_rank = 0.0
    positives = 0
    negatives = 0
    negative_clean = 0

    for item in questions:
        question = item["question"]
        expected = list(item["expected"])
        if hybrid:
            results = hybrid_search(
                passages, question, limit=limit, vector_searcher=searcher
            )
        else:
            results = search(list(passages), question, limit=limit)
        keys = [passage_key(result.passage) for result in results]
        if expected:
            positives += 1
            rank: int | None = None
            for position, key in enumerate(keys, start=1):
                if key in expected:
                    rank = position
                    break
            if rank is not None:
                hits += 1
                reciprocal_rank += 1.0 / rank
            details.append(
                {
                    "question": question,
                    "expected": expected,
                    "returned": keys,
                    "rank": rank,
                }
            )
        else:
            negatives += 1
            clean = not keys
            if clean:
                negative_clean += 1
            details.append(
                {
                    "question": question,
                    "expected": [],
                    "returned": keys,
                    "clean": clean,
                }
            )

    return {
        "mode": "hybrid" if hybrid else "keyword",
        "limit": limit,
        "questions": len(questions),
        "positive_questions": positives,
        "hit_at_limit": round(hits / positives, 4) if positives else 0.0,
        "mrr": round(reciprocal_rank / positives, 4) if positives else 0.0,
        "negative_questions": negatives,
        "negative_clean_rate": (
            round(negative_clean / negatives, 4) if negatives else None
        ),
        "details": details,
    }


def _format_row(result: dict[str, Any]) -> str:
    negative = result["negative_clean_rate"]
    negative_text = "n/a" if negative is None else f"{negative:.4f}"
    return (
        f"{result['mode']:<8} {result['hit_at_limit']:.4f}  "
        f"{result['mrr']:.4f}  {negative_text}"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="private_assistant.eval.rag_eval",
        description="Compare keyword and hybrid retrieval on a local question set.",
    )
    parser.add_argument(
        "--compare",
        action="store_true",
        help="also run the hybrid (keyword + embeddings) retrieval",
    )
    parser.add_argument("--json", action="store_true", help="print structured JSON")
    parser.add_argument("--limit", type=int, default=DEFAULT_LIMIT, help="top-k limit")
    parser.add_argument(
        "--questions",
        type=Path,
        default=QUESTIONS_PATH,
        help="path to the questions JSON file",
    )
    args = parser.parse_args(argv)

    try:
        settings = Settings.from_env().validated()
        questions = load_questions(args.questions)
    except (ConfigurationError, OSError, ValueError) as exc:
        print(f"Error: {exc}")
        return 1

    passages = load_passages(
        settings.data_dir,
        max_file_bytes=settings.max_file_bytes,
        max_files=settings.max_files,
        max_passages=settings.max_passages,
    )
    keyword_result = evaluate(
        questions, passages, searcher=None, hybrid=False, limit=args.limit
    )
    payload: dict[str, Any] = {"keyword": keyword_result}
    if args.compare:
        searcher = build_default_searcher(settings)
        payload["hybrid"] = evaluate(
            questions,
            passages,
            searcher=searcher,
            hybrid=True,
            limit=args.limit,
        )
        if searcher is None:
            payload["note"] = "PRIVATE_VECTOR_ENABLED=false; hybrid used keyword only."

    if args.json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0

    print(
        f"Retrieval eval: {len(questions)} questions, "
        f"{keyword_result['positive_questions']} positive, "
        f"{keyword_result['negative_questions']} negative, k={args.limit}"
    )
    print(f"{'mode':<8} {'hit@k':>6}  {'MRR':>6}  neg_clean")
    for key in ("keyword", "hybrid"):
        if key in payload:
            print(_format_row(payload[key]))
    note = payload.get("note")
    if note:
        print(f"Note: {note}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
