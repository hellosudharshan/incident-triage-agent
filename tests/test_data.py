from incident_triage.data import MINUTES, build_world


def test_world_is_deterministic():
    a, b = build_world("s05"), build_world("s05")
    err_a = a.metrics["checkout-api"]["error_rate_pct"]
    err_b = b.metrics["checkout-api"]["error_rate_pct"]
    assert (err_a == err_b).all()
    assert len(a.logs) == len(b.logs)


def test_incident_changes_only_target_service():
    w = build_world("s05")  # bad deploy on checkout-api
    err = w.metrics["checkout-api"]["error_rate_pct"]
    assert len(err) == MINUTES
    assert err[-10:].mean() > 10 * err[:90].mean()
    assert w.metrics["search-api"]["error_rate_pct"][-10:].mean() < 2


def test_loghub_background_logs_loaded():
    w = build_world("s16")
    hdfs = [r for r in w.logs if r["service"] == "hdfs-datanode"]
    apache = [r for r in w.logs if r["service"] == "web-frontend"]
    assert len(hdfs) > 1000 and len(apache) > 1000
    assert any("PacketResponder" in r["message"] for r in hdfs)
