"""Lazy BGE embeddings persisted in local Qdrant, with SQLite as evidence authority."""
from __future__ import annotations

import os
from hashlib import sha256
from pathlib import Path
from threading import Lock

from .storage import Store

_model = None
_model_lock = Lock()


def _encoder():
    global _model
    if _model is None:
        with _model_lock:
            if _model is None:
                from sentence_transformers import SentenceTransformer

                _model = SentenceTransformer(os.getenv("AION_EMBEDDING_MODEL", "BAAI/bge-small-en-v1.5"),
                                             device="cpu")
    return _model


class DenseMemory:
    def __init__(self, store: Store, path: str | Path | None = None):
        from qdrant_client import QdrantClient

        self.store = store
        self.path = Path(path or os.getenv("AION_QDRANT_PATH", str(Path(store.conn.execute("PRAGMA database_list").fetchone()[2]).parent / "qdrant")))
        self.path.mkdir(parents=True, exist_ok=True)
        self.client = QdrantClient(path=str(self.path))
        self.collection = "aion_documents_bge_v1"

    def index(self, documents: list[dict] | None = None, *, batch_size: int = 32) -> dict:
        from qdrant_client.models import Distance, PointStruct, VectorParams

        documents = documents if documents is not None else self.store.list_documents(limit=10000)
        if not documents:
            return {"indexed": 0, "available": 0, "model": os.getenv("AION_EMBEDDING_MODEL", "BAAI/bge-small-en-v1.5")}
        model = _encoder()
        dimension = (model.get_embedding_dimension() if hasattr(model, "get_embedding_dimension")
                     else model.get_sentence_embedding_dimension())
        if not self.client.collection_exists(self.collection):
            self.client.create_collection(self.collection, vectors_config=VectorParams(size=dimension, distance=Distance.COSINE))
        indexed = 0
        for offset in range(0, len(documents), batch_size):
            batch = documents[offset:offset + batch_size]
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
        return {"indexed": indexed, "available": self.client.count(self.collection).count,
                "model": os.getenv("AION_EMBEDDING_MODEL", "BAAI/bge-small-en-v1.5")}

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

    def close(self) -> None:
        self.client.close()
