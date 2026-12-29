"""Lazy BGE embeddings persisted in local Qdrant, with SQLite as evidence authority."""
from __future__ import annotations

import os
import time
from collections.abc import Callable
from hashlib import sha256
from pathlib import Path
from threading import Lock

import numpy as np

from .storage import Store

_model = None
_model_lock = Lock()


def _encoder():
    global _model
    if _model is None:
        with _model_lock:
            if _model is None:
                from sentence_transformers import SentenceTransformer

                _model = SentenceTransformer(os.getenv("NEOTRIX_EMBEDDING_MODEL", "BAAI/bge-small-en-v1.5"),
                                             device="cpu")
    return _model


class DenseMemory:
    def __init__(self, store: Store, path: str | Path | None = None):
        from qdrant_client import QdrantClient

        self.store = store
        database_path = Path(store.conn.execute("PRAGMA database_list").fetchone()[2])
        default_path = database_path.parent / "qdrant" if database_path.name == "neotrix.sqlite3" else database_path.with_name(database_path.stem + ".qdrant")
        url = os.getenv("NEOTRIX_QDRANT_URL", "").strip() if path is None else ""
        self.path = None if url else Path(path or os.getenv("NEOTRIX_QDRANT_PATH", str(default_path)))
        if url:
            if not url.startswith("https://"):
                raise ValueError("Hosted Qdrant must use HTTPS")
            self.client = QdrantClient(url=url, api_key=os.getenv("NEOTRIX_QDRANT_API_KEY") or None,
                                       timeout=15)
        else:
            self.path.mkdir(parents=True, exist_ok=True)
            self.client = QdrantClient(path=str(self.path))
        self.collection = "neotrix_documents_bge_v1"

    def index(self, documents: list[dict] | None = None, *, batch_size: int = 32,
              progress: Callable[[dict], None] | None = None) -> dict:
        from qdrant_client.models import Distance, PointStruct, VectorParams

        documents = documents if documents is not None else self.store.list_documents(limit=10000)
        if not documents:
            return {"indexed": 0, "available": 0, "model": os.getenv("NEOTRIX_EMBEDDING_MODEL", "BAAI/bge-small-en-v1.5")}
        model = _encoder()
        dimension = (model.get_embedding_dimension() if hasattr(model, "get_embedding_dimension")
                     else model.get_sentence_embedding_dimension())
        if not self.client.collection_exists(self.collection):
            self.client.create_collection(self.collection, vectors_config=VectorParams(size=dimension, distance=Distance.COSINE))
        indexed = 0
        started = time.perf_counter()
        total = len(documents)
        lookup_batch_size = batch_size if progress else max(256, batch_size)
        for offset in range(0, len(documents), lookup_batch_size):
            if progress:
                elapsed = time.perf_counter() - started
                done = min(offset, total)
                rate = done / elapsed if elapsed and done else 0.0
                remaining = (total - done) / rate if rate else None
                percent = round(done / total * 100, 1) if total else 100.0
                progress({"stage": f"embedding {done}/{total} ({percent}%) · {rate:.1f} records/s · ETA "
                                   f"{remaining:.0f}s" if remaining is not None else
                                   f"embedding {done}/{total} ({percent}%) · estimating ETA"})
            batch = documents[offset:offset + lookup_batch_size]
            ids = [int(sha256(d["id"].encode()).hexdigest()[:15], 16) for d in batch]
            existing = self.client.retrieve(self.collection, ids=ids, with_payload=False, with_vectors=False)
            present = {point.id for point in existing}
            pending = [(doc, point_id) for doc, point_id in zip(batch, ids) if point_id not in present]
            if not pending:
                continue
            texts = [f"{doc['title']}\n{doc['text'][:4000]}" for doc, _ in pending]
            vectors = model.encode(texts, batch_size=batch_size, normalize_embeddings=True, show_progress_bar=False)
            points = [PointStruct(id=point_id, vector=vector.tolist(),
                                  payload={"document_id": doc["id"], "source": doc["source"],
                                           "observed_at": doc["observed_at"], "ingested_at": doc["ingested_at"],
                                           "published_at": doc.get("published_at")})
                      for (doc, point_id), vector in zip(pending, vectors)]
            self.client.upsert(self.collection, points=points, wait=True)
            indexed += len(points)
            if progress:
                done = min(offset + len(batch), total)
                elapsed = time.perf_counter() - started
                rate = done / elapsed if elapsed else 0.0
                remaining = (total - done) / rate if rate else None
                percent = round(done / total * 100, 1) if total else 100.0
                progress({"stage": f"embedding {done}/{total} ({percent}%) · {rate:.1f} records/s · ETA "
                                   f"{remaining:.0f}s" if remaining is not None else
                                   f"embedding {done}/{total} ({percent}%) · estimating ETA"})
        if progress:
            elapsed = time.perf_counter() - started
            rate = total / elapsed if elapsed else 0.0
            progress({"stage": f"embedding {total}/{total} (100%) · {rate:.1f} records/s · ETA 0s"})
        return {"indexed": indexed, "available": self.client.count(self.collection).count,
                "model": os.getenv("NEOTRIX_EMBEDDING_MODEL", "BAAI/bge-small-en-v1.5")}

    def search(self, question: str, *, as_of: str | None = None, limit: int = 20) -> list[dict]:
        if not self.client.collection_exists(self.collection):
            return []
        vector = _encoder().encode([question], normalize_embeddings=True, show_progress_bar=False)[0].tolist()
        # Rank the complete indexed window before applying SQLite's authoritative
        # availability gate. Post-filtering only the top K can hide all older hits.
        indexed = self.client.count(self.collection).count
        if indexed == 0:
            return []
        hits = self.client.query_points(self.collection, query=vector, limit=min(10000, indexed),
                                        with_payload=True).points
        permitted = {d["id"]: d for d in self.store.list_documents(limit=10000, as_of=as_of)}
        return [{**permitted[hit.payload["document_id"]], "dense_score": hit.score}
                for hit in hits if hit.payload["document_id"] in permitted][:limit]

    def vectors_for(self, documents: list[dict]) -> np.ndarray:
        """Return indexed vectors aligned with documents without re-encoding them."""
        if not documents:
            return np.empty((0, 0), dtype=np.float32)
        point_ids = [int(sha256(doc["id"].encode()).hexdigest()[:15], 16) for doc in documents]
        vectors: dict[int, list[float]] = {}
        for offset in range(0, len(point_ids), 256):
            points = self.client.retrieve(self.collection, ids=point_ids[offset:offset + 256],
                                          with_payload=False, with_vectors=True)
            for point in points:
                vector = point.vector
                if isinstance(vector, dict):
                    vector = next(iter(vector.values()), None)
                if vector is not None:
                    vectors[point.id] = vector
        missing = [str(point_id) for point_id in point_ids if point_id not in vectors]
        if missing:
            raise RuntimeError(f"Dense index is missing {len(missing)} vectors after indexing")
        return np.asarray([vectors[point_id] for point_id in point_ids], dtype=np.float32)

    def delete_documents(self, document_ids: list[str]) -> int:
        """Remove vectors for deleted source documents from the local index."""
        if not document_ids or not self.client.collection_exists(self.collection):
            return 0
        from qdrant_client.models import FieldCondition, Filter, MatchAny

        self.client.delete(self.collection, points_selector=Filter(must=[
            FieldCondition(key="document_id", match=MatchAny(any=document_ids))
        ]), wait=True)
        return len(document_ids)

    def close(self) -> None:
        self.client.close()
