from neotrix.council_graph import investigate


def test_council_specialists_execute_and_checkpoint(tmp_path, monkeypatch):
    monkeypatch.setattr("neotrix.council_graph.is_configured", lambda: False)
    documents = [{"id": "a", "source": "one", "title": "Quantum Sensor",
                  "text": "Quantum sensor research", "published_at": "2025-01-01T00:00:00Z"},
                 {"id": "b", "source": "two", "title": "Solar Storage",
                  "text": "Solar storage research", "published_at": "2025-02-01T00:00:00Z"}]
    opportunity = {"id": "opp", "hypothesis": "Investigate a connection", "evidence_ids": ["a", "b"],
                   "signal_ids": [], "test": "Compare time series"}
    result = investigate(opportunity, documents, tmp_path / "checkpoints.sqlite3", "test-thread")
    assert result["mode"] == "deterministic"
    assert result["status"] == "supported"
    assert len(result["findings"]) == 11
    assert (tmp_path / "checkpoints.sqlite3").exists()
    assert result["findings"][-1]["role"] == "Controller"
    assert {"Researcher", "Analyst", "Forecaster", "Critic", "Strategist", "Evidence Verifier",
            "Risk Analyst", "Builder", "Controller"} <= {finding["role"] for finding in result["findings"]}


def test_council_bounded_adversarial_review(tmp_path):
    documents = [{"id": "a", "source": "one", "title": "Alpha Beta", "text": "Alpha Beta research",
                  "published_at": "2025-01-01T00:00:00Z"},
                 {"id": "b", "source": "two", "title": "Alpha Beta", "text": "Alpha Beta is not established",
                  "published_at": "2025-02-01T00:00:00Z"}]
    retrieval = {"evidence": [{"document": documents[0]}], "paths": [{"node_ids": ["alpha", "beta"]}],
                 "agreements": [{"relation": "possible_contradiction", "entity": "Alpha Beta"}]}
    result = investigate({"id": "opp", "hypothesis": "Alpha Beta connection", "evidence_ids": ["a", "b"]},
                         documents, tmp_path / "review.sqlite3", "review-thread",
                         retrieval=retrieval, max_reviews=2)
    assert result["status"] == "needs_validation"
    assert result["review_rounds"] == 2
    assert len([f for f in result["findings"] if f["role"] == "Controller"]) == 2
    assert result["findings"][0]["result"]["graphrag_paths"] == 1
