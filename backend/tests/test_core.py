import asyncio

import pytest
from neotrix.chronos import changes, query
from neotrix.perception import ingest_bytes, ingest_url
from neotrix.storage import Store


def test_ingestion_dedup_and_time_travel(tmp_path):
    path = tmp_path / "neotrix.sqlite3"
    store = Store(path)
    data = b'title,text,published_at,observed_at\nAlpha,Quantum battery research,2024-01-02,2024-01-03\nBeta,New storage system,,2024-02-01\n'
    docs = ingest_bytes(store, "sample.csv", data)
    assert len(docs) == 2
    assert docs[0]["published_at"].startswith("2024-01-02")
    assert docs[1]["published_at"] is None
    assert len(query(store, "quantum")) == 1
    assert len(store.list_documents(as_of="2024-01-15T00:00:00+00:00")) == 0
    duplicate = ingest_bytes(store, "sample.csv", data)[0]
    assert duplicate["inserted"] is False and duplicate['id'] == docs[0]['id']
    corrected = ingest_bytes(store, 'sample.csv', data.replace(b'2024-01-02', b'2024-01-04'))[0]
    assert corrected['inserted'] and corrected['id'] != docs[0]['id']
    store.close()
    reopened = Store(path)
    assert len(reopened.list_documents()) == 3
    assert reopened.get_documents_by_ids([docs[0]['id']])[0]['id'] == docs[0]['id']
    assert changes(reopened, days=30, as_of="2024-02-02T00:00:00+00:00")["recent_documents"] == 0


def test_artifact_and_audit(tmp_path):
    store = Store(tmp_path / "a.sqlite3")
    artifact = store.add_artifact("signals", {"items": [{"id": "x"}]})
    store.audit("test", {"ok": True})
    assert store.list_artifacts("signals")[0]["id"] == artifact["id"]
    assert store.list_audit()[0]["payload"]["ok"]


def test_temporal_offsets_and_private_remote_block(tmp_path):
    store = Store(tmp_path / "offsets.sqlite3")
    store.add_document({"source": "fixture", "title": "Offset", "text": "Dated event",
                        "content_hash": "offset", "observed_at": "2024-01-01T23:00:00Z",
                        "ingested_at": "2024-01-02T00:00:00Z"})
    assert store.list_documents(as_of="2024-01-02T05:29:00+05:30") == []
    assert len(store.list_documents(as_of="2024-01-02T05:30:00+05:30")) == 1
    with pytest.raises(ValueError, match="public"):
        asyncio.run(ingest_url(store, "http://127.0.0.1/private"))


def test_future_publication_is_hidden_from_historical_query(tmp_path):
    store = Store(tmp_path / "future.sqlite3")
    store.add_document({"source": "fixture", "title": "Future", "text": "Future research",
                        "content_hash": "future", "published_at": "2025-02-01T00:00:00Z",
                        "observed_at": "2025-01-01T00:00:00Z",
                        "ingested_at": "2025-01-01T00:00:00Z"})
    assert store.list_documents(as_of="2025-01-15T00:00:00Z") == []
    assert len(store.list_documents(as_of="2025-02-02T00:00:00Z")) == 1


def test_atom_ingestion_preserves_article_link_and_publication(tmp_path):
    store = Store(tmp_path / "atom.sqlite3")
    feed = b'''<feed xmlns="http://www.w3.org/2005/Atom">
      <entry><title>Sensor study</title><summary>New sensing method</summary>
      <published>2025-03-04T12:00:00Z</published>
      <link rel="alternate" href="https://example.org/paper/1"/></entry>
    </feed>'''
    documents = ingest_bytes(store, "research.atom", feed)
    assert len(documents) == 1
    assert documents[0]["published_at"] == "2025-03-04T12:00:00+00:00"
    assert documents[0]["metadata"]["url"] == "https://example.org/paper/1"
