from app.snapshot_store import SnapshotStore


def test_snapshot_round_trip():
    store = SnapshotStore(ttl_seconds=60)
    snapshot_id = store.put("repository context", {"full_name": "org/repo"})
    assert store.get(snapshot_id) == ("repository context", {"full_name": "org/repo"})
