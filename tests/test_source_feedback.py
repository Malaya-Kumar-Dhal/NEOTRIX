from neotrix.storage import Store


def test_source_health_and_schedule_changes_persist(tmp_path):
    store = Store(tmp_path / "source.sqlite3")
    try:
        source = store.add_source("https://example.org/feed.xml", "Example", 900)
        store.record_source_poll(source["id"], inserted=3)
        store.record_source_poll(source["id"], error_type="TimeoutError")
        health = store.source_history(source["id"])
        assert health["reliability"] == .5
        assert health["last_status"] == "failed"
        assert store.update_source(source["id"], interval_seconds=1800, enabled=False)["enabled"] == 0
        assert store.get_source(source["id"])["interval_seconds"] == 1800
    finally:
        store.close()


def test_feedback_config_version_and_rollback(tmp_path):
    store = Store(tmp_path / "feedback.sqlite3")
    try:
        document = store.add_document({"source": "fixture", "title": "Evidence", "text": "Observed",
                                       "content_hash": "feedback"})
        store.add_feedback("document", document["id"], 1)
        store.add_feedback("document", document["id"], -1)
        assert store.feedback_ratings("document")[document["id"]] == 0
        first = store.save_ranking_config(.01)
        second = store.save_ranking_config(.03)
        restored = store.rollback_ranking_config(first["version"])
        assert second["version"] > first["version"]
        assert restored["retrieval_feedback_weight"] == .01
        assert restored["version"] > second["version"]
    finally:
        store.close()
