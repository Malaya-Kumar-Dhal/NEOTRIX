import numpy as np
from neotrix import stream_density


class Encoder:
    def encode(self, texts, **_):
        return np.asarray([[1.0, 0.0] if "Battery" in text else [0.0, 1.0]
                           for text in texts], dtype=float)


def _doc(key, title, source, day):
    return {"id": key, "title": title, "text": title, "source": source,
            "published_at": f"2025-01-{day:02d}T00:00:00+00:00",
            "metadata": {"domain": "energy" if source == "a" else "materials"}}


def test_incremental_microclusters_reuse_state_and_support_signals(monkeypatch):
    monkeypatch.setattr(stream_density, "_encoder", Encoder)
    first_docs = [_doc("a1", "Battery cell", "a", 1), _doc("a2", "Battery plant", "b", 2)]
    first = stream_density.update_stream(first_docs)
    assert first["indexed_new"] == 2
    assert len(first["clusters"]) == 1
    cluster = first["clusters"][0]
    assert cluster["cross_domain_convergence"]
    assert cluster["independent_corroboration"] > 0
    same = stream_density.update_stream(first_docs, first["state"])
    assert same["indexed_new"] == 0
    assert same["clusters"][0]["id"] == cluster["id"]
    new = stream_density.update_stream(first_docs + [_doc("a3", "Battery pack", "c", 3)], same["state"])
    assert new["indexed_new"] == 1
    assert new["clusters"][0]["id"] == cluster["id"]
    assert len(new["clusters"][0]["evidence_ids"]) == 3


def test_stream_reuses_existing_embeddings(monkeypatch):
    class NoReencode:
        def encode(self, *_args, **_kwargs):
            raise AssertionError("existing dense vectors should be reused")

    monkeypatch.setattr(stream_density, "_encoder", NoReencode)
    docs = [{"id": "a", "source": "one", "title": "Battery cell", "text": "battery",
             "observed_at": "2025-01-01T00:00:00Z"},
            {"id": "b", "source": "two", "title": "Battery system", "text": "battery",
             "observed_at": "2025-02-01T00:00:00Z"}]

    result = stream_density.update_stream(docs, vectors=np.array([[1.0, 0.0], [1.0, 0.0]]))

    assert result["indexed_new"] == 2
    assert len(result["clusters"]) == 1
