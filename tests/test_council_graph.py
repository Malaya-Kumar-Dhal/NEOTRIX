from aion.council_graph import investigate


def test_ten_council_specialists_execute_and_checkpoint(tmp_path):
    documents = [{"id": "a", "source": "one", "title": "Quantum Sensor",
                  "text": "Quantum sensor research", "published_at": "2025-01-01T00:00:00Z"},
                 {"id": "b", "source": "two", "title": "Solar Storage",
                  "text": "Solar storage research", "published_at": "2025-02-01T00:00:00Z"}]
    opportunity = {"id": "opp", "hypothesis": "Investigate a connection", "evidence_ids": ["a", "b"],
                   "signal_ids": [], "test": "Compare time series"}
    result = investigate(opportunity, documents, tmp_path / "checkpoints.sqlite3", "test-thread")
    assert result["mode"] == "deterministic"
    assert result["status"] == "supported"
    assert len(result["findings"]) == 10
    assert (tmp_path / "checkpoints.sqlite3").exists()
    assert result["findings"][-1]["role"] == "Validator"
