"""Local sentence-transformers embeddings with lazy model loading.

The model runs on this machine only. ``sentence-transformers`` is imported on
first use so environments without the heavy dependency (and keyword-only test
runs) keep working. The first real run may download the model from Hugging Face
once; after that the cache makes it offline. Document contents are never sent
anywhere — only local model inference is used.
"""

from __future__ import annotations

import threading
from collections.abc import Sequence
from typing import Protocol


class EmbeddingUnavailable(RuntimeError):
    """Raised when embeddings cannot be produced locally."""


class Embedder(Protocol):
    def embed(self, texts: Sequence[str]) -> list[list[float]]: ...


_MODEL_CACHE: dict[str, object] = {}
_MODEL_LOCK = threading.Lock()


def _load_model(model_name: str) -> object:
    with _MODEL_LOCK:
        cached = _MODEL_CACHE.get(model_name)
        if cached is not None:
            return cached
        try:
            from sentence_transformers import SentenceTransformer
        except ImportError as exc:
            raise EmbeddingUnavailable(
                "sentence-transformers is not installed; install private_assistant "
                "requirements or set PRIVATE_VECTOR_ENABLED=false."
            ) from exc
        try:
            model = SentenceTransformer(model_name, device="cpu")
        except Exception as exc:  # noqa: BLE001 - never leak paths or document text
            raise EmbeddingUnavailable(
                f"Embedding model '{model_name}' could not be loaded locally."
            ) from exc
        _MODEL_CACHE[model_name] = model
        return model


class SentenceTransformerEmbedder:
    """Computes normalized embeddings locally with a cached model instance."""

    def __init__(self, model_name: str) -> None:
        self.model_name = model_name

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        if not texts:
            return []
        model = _load_model(self.model_name)
        try:
            vectors = model.encode(  # type: ignore[attr-defined]
                list(texts),
                normalize_embeddings=True,
                show_progress_bar=False,
            )
        except Exception as exc:  # noqa: BLE001 - sanitized error only
            raise EmbeddingUnavailable("Local embedding calculation failed.") from exc
        result: list[list[float]] = []
        for vector in vectors:
            result.append([float(value) for value in vector])
        return result
