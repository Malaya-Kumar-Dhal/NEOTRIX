from concurrent.futures import ThreadPoolExecutor

from neotrix.storage import Store


def test_store_uses_independent_connections_across_request_threads(tmp_path):
    store = Store(tmp_path / "threads.sqlite3")
    def work(index):
        store.add_artifact("parallel", {"index": index})
        return store.list_artifacts("parallel", 100)

    with ThreadPoolExecutor(max_workers=12) as pool:
        results = list(pool.map(work, range(30)))
    assert len(results) == 30
    assert len(store.list_artifacts("parallel", 100)) == 30
    assert len({id(connection) for connection in store._connections}) > 1
    store.close()
