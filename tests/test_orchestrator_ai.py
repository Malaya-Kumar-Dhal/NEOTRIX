from neotrix import orchestrator


def test_orchestrator_insights_are_optional_without_key(monkeypatch):
    monkeypatch.setattr(orchestrator, "is_configured", lambda: False)
    assert orchestrator._interpret_outputs([], [], [], []) is None


def test_orchestrator_interpretation_validates_citations_without_changing_scores(monkeypatch):
    monkeypatch.setattr(orchestrator, "is_configured", lambda: True)
    captured = {}

    def fake_infer(prompt, **kwargs):
        captured["prompt"] = prompt
        captured["engine"] = kwargs["engine"]
        return orchestrator.IntelligenceInsights(insights=[orchestrator.EngineInsight(
            engine="RADAR", subject="signal-x", explanation="A source-supported rise is visible.",
            evidence_ids=["doc-1", "invented"], uncertainty="The observation window is short.")])

    monkeypatch.setattr(orchestrator, "infer", fake_infer)
    signal = {"id": "signal-x", "term": "quantum", "score": 87, "growth": 1.2, "evidence_ids": ["doc-1"]}
    result = orchestrator._interpret_outputs(
        [{"id": "doc-1", "title": "Trial", "source": "source-a", "text": "Evidence excerpt"}],
        [signal], [], [])
    assert result["status"] == "available"
    assert result["insights"][0]["evidence_ids"] == ["doc-1"]
    assert signal["score"] == 87
    assert captured["engine"] == "orchestrator"
