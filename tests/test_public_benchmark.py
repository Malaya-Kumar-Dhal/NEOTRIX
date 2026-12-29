from neotrix.public_benchmark import (
    GROUND_TRUTH,
    SCENARIOS,
    _months,
    _next_month,
    evaluate,
)


def test_month_bounds_and_future_labels_do_not_change_cutoff_detection():
    assert _next_month("2022-12") == "2023-01"
    assert len(_months("2022-04", "2023-04")) == 12
    scenario = SCENARIOS[0]
    records = []
    for i, month in enumerate(_months(scenario["start"], scenario["cutoff"])):
        records.append({"scenario": scenario["id"], "query": "chatgpt", "id": f"old-{i}", "source": "hackernews",
                        "month": month, "timestamp": month + "-01T00:00:00Z", "tokens": ["chatgpt"]})
    payload = {"source": "fixture", "fetched_at": "2026-01-01", "ground_truth_rule": GROUND_TRUTH,
               "records": records, "limitations": "fixture"}
    first = evaluate(payload)["scenarios"][0]
    for i in range(10):
        records.append({"scenario": scenario["id"], "query": "chatgpt", "id": f"new-{i}", "source": "hackernews",
                        "month": "2022-12", "timestamp": "2022-12-01T00:00:00Z", "tokens": ["chatgpt"]})
    second = evaluate(payload)["scenarios"][0]
    assert first["labels"][0]["radar_detected_at_cutoff"] == second["labels"][0]["radar_detected_at_cutoff"]
    assert second["labels"][0]["ground_truth_emerged"]
