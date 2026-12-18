"""Persistent local Chroma index for semantic passage search.

The index lives outside the read-only data directory (default
``.cache/private_assistant/chroma``) and is updated incrementally: only new or
changed passages are embedded. Passage ids are content hashes, so edits replace
their old vector automatically. Any backend failure raises
``VectorSearchError`` and callers fall back to keyword retrieval.
"""

from __future__ import annotations

import hashlib
import threading
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from .config import Settings
from .documents import Passage
from .embeddings import Embedder, SentenceTransformerEmbedder
from .retrieval import VectorSearcher, VectorSearchError, passage_key

COLLECTION_NAME = "myparcel_private"

_CLIENTS: dict[str, Any] = {}
_CLIENTS_LOCK = threading.Lock()


def _passage_id(passage: Passage) -> str:
    content = f"{passage.source}\0{passage.locator}\0{passage.text}"
    return "p_" + hashlib.sha256(content.encode("utf-8")).hexdigest()[:32]


def _open_chroma_client(index_dir: Path) -> Any:
    key = str(index_dir.resolve())
    with _CLIENTS_LOCK:
        cached = _CLIENTS.get(key)
        if cached is not None:
            return cached
        try:
            import chromadb
        except ImportError as exc:
            raise VectorSearchError(
                "chromadb is not installed; install private_assistant requirements "
                "or set PRIVATE_VECTOR_ENABLED=false."
            ) from exc
        try:
            index_dir.mkdir(parents=True, exist_ok=True)
            client = chromadb.PersistentClient(path=key)
        except Exception as exc:  # noqa: BLE001 - sanitized error only
            raise VectorSearchError("The local vector index could not be opened.") from exc
        _CLIENTS[key] = client
        return client


class SentenceTransformerVectorSearcher:
    """Embeds passages with a local model and queries a persistent Chroma collection."""

    def __init__(
        self,
        *,
        model_name: str,
        index_dir: Path,
        max_distance: float | None = 0.75,
        embedder: Embedder | None = None,
        client_factory: Callable[[Path], Any] | None = None,
    ) -> None:
        self.model_name = model_name
        self.index_dir = Path(index_dir)
        self.max_distance = max_distance
        self._embedder: Embedder = embedder or SentenceTransformerEmbedder(model_name)
        self._client_factory = client_factory or _open_chroma_client
        self._lock = threading.Lock()

    def _collection(self) -> Any:
        client = self._client_factory(self.index_dir)
        try:
            return client.get_or_create_collection(
                name=COLLECTION_NAME,
                metadata={"hnsw:space": "cosine"},
            )
        except Exception as exc:  # noqa: BLE001 - sanitized error only
            raise VectorSearchError("The local vector collection is unavailable.") from exc

    def _sync(self, collection: Any, passages: Sequence[Passage]) -> None:
        desired: dict[str, tuple[str, Passage]] = {}
        for passage in passages:
            desired.setdefault(_passage_id(passage), (passage_key(passage), passage))

        try:
            existing = collection.get(include=["metadatas"])
        except Exception as exc:  # noqa: BLE001
            raise VectorSearchError("The local vector collection could not be read.") from exc
        existing_ids = {str(item) for item in (existing.get("ids") or [])}

        stale = sorted(existing_ids - set(desired))
        if stale:
            try:
                collection.delete(ids=stale)
            except Exception as exc:  # noqa: BLE001
                raise VectorSearchError("Stale vectors could not be removed.") from exc

        missing = [ident for ident in desired if ident not in existing_ids]
        if not missing:
            return
        texts = [desired[ident][1].text for ident in missing]
        try:
            vectors = self._embedder.embed(texts)
        except VectorSearchError:
            raise
        except Exception as exc:  # noqa: BLE001 - fallback to keyword
            raise VectorSearchError("Local embeddings are unavailable.") from exc
        if len(vectors) != len(missing):
            raise VectorSearchError("The embedding model returned an unexpected count.")
        metadatas = [
            {
                "key": desired[ident][0],
                "source": desired[ident][1].source,
                "locator": desired[ident][1].locator,
            }
            for ident in missing
        ]
        try:
            collection.add(
                ids=missing,
                embeddings=[list(vector) for vector in vectors],
                documents=texts,
                metadatas=metadatas,
            )
        except Exception as exc:  # noqa: BLE001
            raise VectorSearchError("Vectors could not be written to the index.") from exc

    def rank(
        self, passages: Sequence[Passage], question: str, limit: int
    ) -> list[str]:
        if not passages or not question.strip() or limit <= 0:
            return []
        with self._lock:
            try:
                collection = self._collection()
                self._sync(collection, passages)
                count = int(collection.count())
                if count <= 0:
                    return []
                try:
                    query_vector = self._embedder.embed([question])[0]
                except VectorSearchError:
                    raise
                except Exception as exc:  # noqa: BLE001
                    raise VectorSearchError("Local embeddings are unavailable.") from exc
                result = collection.query(
                    query_embeddings=[list(query_vector)],
                    n_results=min(max(limit, 1), count),
                    include=["metadatas", "distances"],
                )
            except VectorSearchError:
                raise
            except Exception as exc:  # noqa: BLE001 - sanitized fallback
                raise VectorSearchError("Vector search is unavailable.") from exc

        metadatas = (result.get("metadatas") or [[]])[0] if isinstance(result, dict) else []
        distances = (result.get("distances") or [[]])[0] if isinstance(result, dict) else []
        ranked: list[str] = []
        for metadata, distance in zip(metadatas or [], distances or [], strict=False):
            if not isinstance(metadata, dict):
                continue
            key = metadata.get("key")
            if not isinstance(key, str) or key in ranked:
                continue
            try:
                distance_value = float(distance)
            except (TypeError, ValueError):
                continue
            if self.max_distance is not None and distance_value > self.max_distance:
                continue
            ranked.append(key)
            if len(ranked) >= limit:
                break
        return ranked


def build_default_searcher(settings: Settings) -> VectorSearcher | None:
    """Return the configured local vector searcher, or None when disabled."""
    if not settings.vector_enabled:
        return None
    return SentenceTransformerVectorSearcher(
        model_name=settings.embed_model,
        index_dir=settings.index_dir,
        max_distance=settings.vector_max_distance,
    )
