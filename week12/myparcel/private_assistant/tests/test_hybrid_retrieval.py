from __future__ import annotations

import math
from pathlib import Path

import pytest
from private_assistant.assistant import _generic_analysis, build_analysis
from private_assistant.config import ConfigurationError, Settings
from private_assistant.documents import Passage
from private_assistant.eval.rag_eval import evaluate, load_questions
from private_assistant.retrieval import (
    VectorSearchError,
    hybrid_search,
    passage_key,
    rrf_fuse,
    search,
)
from private_assistant.vector_index import SentenceTransformerVectorSearcher


class FakeSearcher:
    def __init__(self, keys: list[str] | Exception) -> None:
        self.keys = keys
        self.calls = 0

    def rank(self, passages, question, limit):
        self.calls += 1
        if isinstance(self.keys, Exception):
            raise self.keys
        return list(self.keys)[:limit]


class FakeEmbedder:
    def __init__(self, mapping: dict[str, list[float]] | None = None) -> None:
        self.mapping = mapping or {}
        self.calls: list[list[str]] = []

    def embed(self, texts):
        batch = list(texts)
        self.calls.append(batch)
        vectors: list[list[float]] = []
        for text in batch:
            if text in self.mapping:
                vectors.append(self.mapping[text])
            else:
                vectors.append([float(len(text) % 11), float(text.count("a") + 1), 1.0])
        return vectors


class FakeCollection:
    def __init__(self) -> None:
        self.ids: list[str] = []
        self.embeddings: dict[str, list[float]] = {}
        self.documents: dict[str, str] = {}
        self.metadatas: dict[str, dict] = {}

    def get(self, include=None):
        result = {"ids": list(self.ids)}
        if include and "metadatas" in include:
            result["metadatas"] = [self.metadatas[ident] for ident in self.ids]
        return result

    def delete(self, ids):
        for ident in ids:
            if ident in self.ids:
                self.ids.remove(ident)
            self.embeddings.pop(ident, None)
            self.documents.pop(ident, None)
            self.metadatas.pop(ident, None)

    def add(self, ids, embeddings, documents, metadatas):
        for index, ident in enumerate(ids):
            self.ids.append(ident)
            self.embeddings[ident] = list(embeddings[index])
            self.documents[ident] = documents[index]
            self.metadatas[ident] = metadatas[index]

    def count(self):
        return len(self.ids)

    def query(self, query_embeddings, n_results, include=None):
        query = query_embeddings[0]
        scored = []
        for ident in self.ids:
            scored.append((_cosine_distance(query, self.embeddings[ident]), ident))
        scored.sort()
        top = scored[:n_results]
        return {
            "ids": [[ident for _, ident in top]],
            "metadatas": [[self.metadatas[ident] for _, ident in top]],
            "distances": [[distance for distance, _ in top]],
        }


def _cosine_distance(left: list[float], right: list[float]) -> float:
    dot = sum(a * b for a, b in zip(left, right, strict=False))
    left_norm = math.sqrt(sum(value * value for value in left))
    right_norm = math.sqrt(sum(value * value for value in right))
    if left_norm == 0 or right_norm == 0:
        return 1.0
    return 1.0 - dot / (left_norm * right_norm)


class FakeClient:
    def __init__(self) -> None:
        self.collections: dict[str, FakeCollection] = {}
        self.paths: list[Path] = []

    def get_or_create_collection(self, name, metadata=None):
        return self.collections.setdefault(name, FakeCollection())


def passage(source: str, locator: str, text: str) -> Passage:
    return Passage(source=source, locator=locator, text=text, kind="contract")


def test_rrf_fuse_orders_and_ignores_duplicates_in_one_ranking() -> None:
    fused = rrf_fuse([["a", "b"], ["b", "c"]])
    assert [key for key, _ in fused] == ["b", "a", "c"]
    assert fused[0][1] == pytest.approx(1 / 62 + 1 / 61)

    duplicates = rrf_fuse([["a", "a", "b"]])
    assert [key for key, _ in duplicates] == ["a", "b"]
    assert duplicates[0][1] == pytest.approx(1 / 61)


def test_hybrid_without_searcher_matches_keyword_search() -> None:
    passages = [
        passage("a.md", "s1", "Invoice INV-2026-001 is open."),
        passage("b.md", "s2", "Drivers rest nine hours."),
        passage("c.md", "s3", "Invoice INV-2026-002 is paid."),
    ]
    question = "Which invoice is open?"
    hybrid = hybrid_search(passages, question, limit=2)
    keyword = search(passages, question, limit=2)
    assert [passage_key(item.passage) for item in hybrid] == [
        passage_key(item.passage) for item in keyword
    ]


def test_hybrid_combines_keyword_and_vector_hits() -> None:
    passages = [
        passage("a.md", "invoice", "Invoice INV-2026-001 is open."),
        passage("b.md", "settlement", "Settlement terms use a 45 day window."),
    ]
    vector_only_key = passage_key(passages[1])
    searcher = FakeSearcher([vector_only_key])
    results = hybrid_search(
        passages, "invoice settlement", limit=2, vector_searcher=searcher
    )
    assert {passage_key(item.passage) for item in results} == {
        passage_key(passages[0]),
        vector_only_key,
    }
    assert searcher.calls == 1


def test_hybrid_vector_only_result_when_no_keyword_match() -> None:
    passages = [
        passage("a.md", "s1", "Invoice INV-2026-001 is open."),
        passage("b.md", "s2", "Drivers rest nine hours."),
    ]
    searcher = FakeSearcher([passage_key(passages[1])])
    results = hybrid_search(
        passages, "mandatory cooldown", limit=3, vector_searcher=searcher
    )
    assert [passage_key(item.passage) for item in results] == [passage_key(passages[1])]


@pytest.mark.parametrize(
    "failure",
    [VectorSearchError("down"), RuntimeError("unexpected")],
)
def test_hybrid_falls_back_to_keyword_when_searcher_fails(failure: Exception) -> None:
    passages = [
        passage("a.md", "s1", "Invoice INV-2026-001 is open."),
        passage("b.md", "s2", "Drivers rest nine hours."),
    ]
    question = "Which invoice is open?"
    results = hybrid_search(
        passages, question, limit=2, vector_searcher=FakeSearcher(failure)
    )
    keyword = search(passages, question, limit=2)
    assert [passage_key(item.passage) for item in results] == [
        passage_key(item.passage) for item in keyword
    ]


def test_hybrid_ignores_unknown_vector_keys() -> None:
    passages = [passage("a.md", "s1", "Invoice INV-2026-001 is open.")]
    results = hybrid_search(
        passages,
        "invoice",
        limit=2,
        vector_searcher=FakeSearcher(["missing.md#nowhere"]),
    )
    assert [passage_key(item.passage) for item in results] == [
        passage_key(passages[0])
    ]


def test_vector_index_is_incremental_and_drops_stale_vectors(tmp_path: Path) -> None:
    client = FakeClient()
    embedder = FakeEmbedder()
    searcher = SentenceTransformerVectorSearcher(
        model_name="fake-model",
        index_dir=tmp_path / "index",
        max_distance=2.0,
        embedder=embedder,
        client_factory=lambda path: client,
    )
    first = passage("a.md", "s1", "Invoice INV-2026-001 is open.")
    second = passage("b.md", "s2", "Drivers rest nine hours.")

    ranked = searcher.rank([first, second], "question one", 2)
    assert len(ranked) == 2
    collection = client.collections["myparcel_private"]
    assert len(collection.ids) == 2
    assert [len(batch) for batch in embedder.calls] == [2, 1]
    assert embedder.calls[1] == ["question one"]

    # Second query with unchanged passages embeds only the question.
    searcher.rank([first, second], "question two", 2)
    assert [len(batch) for batch in embedder.calls] == [2, 1, 1]
    assert collection.count() == 2

    # Editing one passage replaces its vector; only the new text is embedded.
    edited = passage("a.md", "s1", "Invoice INV-2026-001 is settled.")
    searcher.rank([edited, second], "question three", 2)
    assert [batch for batch in embedder.calls[3:]] == [[edited.text], ["question three"]]
    assert collection.count() == 2
    assert edited.text in collection.documents.values()
    assert first.text not in collection.documents.values()

    # Removing a passage deletes its vector.
    searcher.rank([edited], "question four", 2)
    assert collection.count() == 1
    assert second.text not in collection.documents.values()


def test_vector_searcher_filters_results_by_max_distance(tmp_path: Path) -> None:
    client = FakeClient()
    embedder = FakeEmbedder(
        {
            "query": [1.0, 0.0, 0.0],
            "alpha text": [1.0, 0.0, 0.0],
            "beta text": [0.0, 1.0, 0.0],
        }
    )
    searcher = SentenceTransformerVectorSearcher(
        model_name="fake-model",
        index_dir=tmp_path / "index",
        max_distance=0.5,
        embedder=embedder,
        client_factory=lambda path: client,
    )
    same = passage("a.md", "s1", "alpha text")
    orthogonal = passage("b.md", "s2", "beta text")
    ranked = searcher.rank([same, orthogonal], "query", 2)
    assert ranked == [passage_key(same)]


def test_vector_searcher_raises_when_embeddings_fail(tmp_path: Path) -> None:
    class BrokenEmbedder:
        def embed(self, texts):
            raise RuntimeError("model offline")

    searcher = SentenceTransformerVectorSearcher(
        model_name="fake-model",
        index_dir=tmp_path / "index",
        embedder=BrokenEmbedder(),
        client_factory=lambda path: FakeClient(),
    )
    with pytest.raises(VectorSearchError):
        searcher.rank([passage("a.md", "s1", "text")], "question", 2)


def test_generic_analysis_uses_hybrid_searcher() -> None:
    passages = [
        passage("a.md", "invoice", "Invoice total is one hundred euros."),
        passage("b.md", "rest", "Drivers receive nine hours of statutory rest every night."),
    ]
    question = "What is the mandatory cooldown for chauffeurs?"
    without_vector = _generic_analysis(passages, question)
    assert without_vector.citations == ()
    assert "could not find" in without_vector.text

    searcher = FakeSearcher([passage_key(passages[1])])
    with_vector = _generic_analysis(passages, question, vector_searcher=searcher)
    assert [citation.source for citation in with_vector.citations] == ["b.md"]
    assert with_vector.citations[0].locator == "rest"


def test_build_analysis_passes_vector_searcher_to_generic_path(tmp_path: Path) -> None:
    passages = [
        passage("a.md", "invoice", "Invoice total is one hundred euros."),
        passage("b.md", "rest", "Drivers receive nine hours of statutory rest every night."),
    ]
    searcher = FakeSearcher([passage_key(passages[1])])
    analysis = build_analysis(
        tmp_path,
        "What is the mandatory cooldown for chauffeurs?",
        passages,
        vector_searcher=searcher,
    )
    assert [citation.source for citation in analysis.citations] == ["b.md"]


def test_eval_metrics_with_fake_searcher() -> None:
    passages = [
        passage("a.md", "invoice", "Invoice total is one hundred euros."),
        passage("b.md", "rest", "Drivers receive nine hours of statutory rest every night."),
    ]
    questions = [
        {"question": "mandatory cooldown", "expected": [passage_key(passages[1])]},
        {"question": "unknown phrases only", "expected": []},
    ]
    searcher = FakeSearcher([passage_key(passages[1])])
    keyword = evaluate(questions, passages, searcher=None, hybrid=False)
    hybrid = evaluate(questions, passages, searcher=searcher, hybrid=True)
    assert keyword["positive_questions"] == 1
    assert keyword["hit_at_limit"] == 0.0
    assert keyword["negative_clean_rate"] == 1.0
    assert hybrid["hit_at_limit"] == 1.0
    assert hybrid["mrr"] == 1.0
    assert hybrid["negative_clean_rate"] == 0.0


def test_eval_questions_file_has_positive_and_negative_cases() -> None:
    questions = load_questions()
    positives = [item for item in questions if item["expected"]]
    negatives = [item for item in questions if not item["expected"]]
    assert len(positives) >= 20
    assert len(negatives) >= 5


def test_settings_reject_index_dir_inside_data_dir(fixtures_root: Path) -> None:
    with pytest.raises(ConfigurationError):
        Settings(
            data_dir=fixtures_root,
            index_dir=fixtures_root / ".chroma",
        ).validated()


def test_from_env_reads_vector_settings(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    index_dir = tmp_path / "vector-index"
    monkeypatch.setenv("PRIVATE_VECTOR_ENABLED", "false")
    monkeypatch.setenv("PRIVATE_EMBED_MODEL", "custom-embed-model")
    monkeypatch.setenv("PRIVATE_INDEX_DIR", str(index_dir))
    monkeypatch.setenv("PRIVATE_VECTOR_MAX_DISTANCE", "0.5")
    monkeypatch.delenv("PRIVATE_DATA_DIR", raising=False)
    resolved = Settings.from_env().validated()
    assert resolved.vector_enabled is False
    assert resolved.embed_model == "custom-embed-model"
    assert resolved.index_dir == index_dir.resolve()
    assert resolved.vector_max_distance == 0.5
