import numpy as np

from incident_triage import anomaly


def flat(n=120, value=50.0, seed=0):
    return value + np.random.default_rng(seed).normal(0, 1, n)


def test_no_anomaly_on_noise():
    assert anomaly.detect({"cpu_pct": flat()}) == []


def test_step_change_is_detected_with_start_time():
    series = flat()
    series[110:] += 30
    [found] = anomaly.detect({"cpu_pct": series})
    assert found["direction"] == "up" and found["z_score"] > 3
    assert found["start_index"] == 110


def test_slow_ramp_is_detected():
    """Regression test: a slow memory leak must not hide inside its own baseline."""
    series = flat()
    series[80:] += np.linspace(0, 25, 40)
    assert [a["metric"] for a in anomaly.detect({"memory_pct": series})] == ["memory_pct"]


def test_drop_is_detected_as_down():
    series = flat()
    series[112:] -= 30
    assert anomaly.detect({"cpu_pct": series})[0]["direction"] == "down"
