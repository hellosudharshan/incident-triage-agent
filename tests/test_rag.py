from incident_triage import rag


def test_all_runbooks_indexed():
    ids = {c.runbook_id for c in rag.load_chunks()}
    assert len(ids) == 10
    assert {"memory_leak", "disk_full", "db_pool_exhausted", "bad_deploy"} <= ids


def test_search_returns_distinct_runbooks_ranked():
    results = rag.search("Timeout waiting for connection from pool, latency rising", k=3)
    assert results[0]["runbook_id"] == "db_pool_exhausted"
    assert len({r["runbook_id"] for r in results}) == 3
    assert results[0]["score"] >= results[1]["score"]


def test_mitigation_text_is_extracted():
    assert rag.mitigation("bad_deploy").startswith("Roll back")
