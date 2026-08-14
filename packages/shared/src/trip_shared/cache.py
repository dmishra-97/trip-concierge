from __future__ import annotations

import hashlib
import json
import math
import time
from typing import Any, Protocol

from trip_shared.models import PlanResult, TripRequest
from trip_shared.settings import Settings, get_settings


def cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=False))
    na = math.sqrt(sum(x * x for x in a)) or 1e-9
    nb = math.sqrt(sum(y * y for y in b)) or 1e-9
    return dot / (na * nb)


class Embedder(Protocol):
    def embed(self, text: str) -> list[float]: ...


class HashEmbedder:
    """Deterministic bag-of-tokens vector for tests and offline demos."""

    def __init__(self, dim: int = 64) -> None:
        self.dim = dim

    def embed(self, text: str) -> list[float]:
        vec = [0.0] * self.dim
        for token in text.lower().split():
            digest = hashlib.sha256(token.encode()).digest()
            idx = int.from_bytes(digest[:2], "big") % self.dim
            sign = 1.0 if digest[2] % 2 == 0 else -1.0
            vec[idx] += sign
        return vec


class SentenceTransformerEmbedder:
    def __init__(self, model_name: str = "all-MiniLM-L6-v2") -> None:
        from sentence_transformers import SentenceTransformer

        self._model = SentenceTransformer(model_name)

    def embed(self, text: str) -> list[float]:
        return self._model.encode(text).tolist()


class SemanticCache:
    def __init__(
        self,
        embedder: Embedder | None = None,
        threshold: float | None = None,
        settings: Settings | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.embedder = embedder or HashEmbedder()
        self.threshold = (
            threshold if threshold is not None else self.settings.cache_similarity_threshold
        )
        self._items: list[tuple[list[float], str, PlanResult, float]] = []

    def _key_text(self, request: TripRequest) -> str:
        # Canonical fields only so paraphrases of the same trip hit the cache.
        return " ".join(
            [
                request.destination.lower(),
                str(request.days),
                request.vibe.lower(),
                request.budget_tier.lower(),
                request.origin or "",
            ]
        )

    def get(self, request: TripRequest) -> tuple[PlanResult | None, float]:
        query = self.embedder.embed(self._key_text(request))
        best: tuple[float, PlanResult] | None = None
        now = time.time()
        ttl = self.settings.cache_ttl_seconds
        alive: list[tuple[list[float], str, PlanResult, float]] = []
        for vec, _text, result, ts in self._items:
            if now - ts > ttl:
                continue
            alive.append((vec, _text, result, ts))
            score = cosine(query, vec)
            if best is None or score > best[0]:
                best = (score, result)
        self._items = alive
        if best and best[0] >= self.threshold:
            cached = best[1].model_copy(deep=True)
            cached.cache_hit = True
            return cached, best[0]
        return None, best[0] if best else 0.0

    def put(self, request: TripRequest, result: PlanResult) -> None:
        text = self._key_text(request)
        self._items.append((self.embedder.embed(text), text, result, time.time()))

    def dump(self) -> list[dict[str, Any]]:
        return [{"text": t, "stored_at": ts} for _, t, _, ts in self._items]


class QdrantSemanticCache(SemanticCache):
    """Optional Qdrant-backed cache; falls back to memory if Qdrant is down."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._qdrant = None
        try:
            from qdrant_client import QdrantClient
            from qdrant_client.http.models import Distance, PointStruct, VectorParams

            self._qdrant = QdrantClient(url=self.settings.qdrant_url, timeout=2)
            existing = {c.name for c in self._qdrant.get_collections().collections}
            if "trip_cache" not in existing:
                self._qdrant.create_collection(
                    "trip_cache",
                    vectors_config=VectorParams(size=64, distance=Distance.COSINE),
                )
            self._PointStruct = PointStruct
        except Exception:
            self._qdrant = None

    def get(self, request: TripRequest) -> tuple[PlanResult | None, float]:
        if self._qdrant is None:
            return super().get(request)
        query = self.embedder.embed(self._key_text(request))
        hits = self._qdrant.search(collection_name="trip_cache", query_vector=query, limit=1)
        if not hits:
            return None, 0.0
        score = float(hits[0].score)
        if score < self.threshold:
            return None, score
        payload = hits[0].payload or {}
        result = PlanResult.model_validate(json.loads(payload["result"]))
        result.cache_hit = True
        return result, score

    def put(self, request: TripRequest, result: PlanResult) -> None:
        super().put(request, result)
        if self._qdrant is None:
            return
        vec = self.embedder.embed(self._key_text(request))
        pid = abs(hash(self._key_text(request))) % (2**63)
        self._qdrant.upsert(
            collection_name="trip_cache",
            points=[
                self._PointStruct(
                    id=pid,
                    vector=vec,
                    payload={"result": result.model_dump_json()},
                )
            ],
        )
