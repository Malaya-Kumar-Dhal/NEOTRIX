from neotrix import api
from neotrix.forge_pipeline import SolutionSpec, execute_pipeline
from neotrix.storage import Store
from fastapi.testclient import TestClient


def test_composed_pipeline_computes_new_outputs():
    spec = SolutionSpec.model_validate({"title": "Measured efficiency", "input_columns": ["group", "input", "output"],
                                        "steps": [{"op": "filter", "column": "input", "comparator": "gt", "value": 0},
                                                  {"op": "feature_ratio", "numerator": "output", "denominator": "input", "output": "efficiency"},
                                                  {"op": "aggregate", "column": "efficiency", "by": ["group"]}]})
    result = execute_pipeline(spec, [{"group": "A", "input": 2, "output": 1},
                                     {"group": "A", "input": 4, "output": 3},
                                     {"group": "B", "input": 0, "output": 2}])
    assert result["output_rows"] == 1
    assert result["table"][0]["mean_efficiency"] == .625


def test_pipeline_api_requires_explicit_approval(tmp_path, monkeypatch):
    store = Store(tmp_path / "forge.sqlite3")
    monkeypatch.setattr(api, "get_store", lambda: store)
    client = TestClient(api.app)
    response = client.post("/api/forge/proposals", json={"title": "Sample simulation", "input_columns": ["value"],
                                                          "steps": [{"op": "simulation", "column": "value", "horizon": 2}]})
    assert response.status_code == 200, response.text
    proposal_id = response.json()["id"]
    assert store.list_artifacts("pipeline_builds") == []
    built = client.post(f"/api/forge/proposals/{proposal_id}/approve", json=[{"value": 2}, {"value": 4}])
    assert built.status_code == 200, built.text
    assert built.json()["output"]["steps"][0]["draws"] == 1000
    assert len(store.list_artifacts("pipeline_builds")) == 1


def test_optuna_tunes_regression_on_computed_data():
    spec = SolutionSpec.model_validate({"title": "Demand regression", "input_columns": ["x", "y"],
                                        "steps": [{"op": "regression", "features": ["x"],
                                                   "target": "y", "tune": True}]})
    result = execute_pipeline(spec, [{"x": x, "y": 2 * x + 1} for x in range(18)])
    step = result["steps"][0]
    assert step["metric"] == "mae"
    assert step["value"] < 1
    assert step["tuning"]["trials"] == 8
