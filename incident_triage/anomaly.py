"""Anomaly detection with a rolling z-score.

For each metric we compare the mean of the most recent points ("recent") with
the mean and spread of an earlier window ("baseline"):

    z = (mean(recent) - mean(baseline)) / std(baseline)

If |z| is above the threshold, the metric is anomalous. It is simple, needs no
training, and is easy to explain. The std has a small floor so that a metric
with almost no noise does not flag on tiny changes.

Why the GAP: the baseline ends 30 minutes before the recent window. Without
it, a slow ramp (e.g. a memory leak) leaks into the baseline, inflates its std
and hides itself. The first version had no gap and missed exactly that case.

    |---- baseline (60m) ----|--- gap (30m) ---|-- recent (10m) --| now
"""

import numpy as np

RECENT = 10  # minutes
GAP = 30  # minutes
BASELINE = 60  # minutes
THRESHOLD = 3.0


def baseline_window(values: np.ndarray) -> np.ndarray:
    end = len(values) - RECENT - GAP
    return values[end - BASELINE : end]


def _std(base: np.ndarray) -> float:
    return max(float(base.std()), 0.05 * abs(float(base.mean())), 1e-6)


def zscore(values: np.ndarray) -> float:
    base = baseline_window(values)
    return float((values[-RECENT:].mean() - base.mean()) / _std(base))


def first_breach(values: np.ndarray, threshold: float = THRESHOLD) -> int | None:
    """Index of the first of 3 consecutive points beyond the threshold (start of the incident)."""
    base = baseline_window(values)
    z = np.abs(values - base.mean()) / _std(base)
    start = len(values) - RECENT - GAP
    for i in range(start, len(values) - 2):
        if (z[i : i + 3] > threshold).all():
            return i
    return None


def detect(metrics: dict[str, np.ndarray], threshold: float = THRESHOLD) -> list[dict]:
    """Return one entry per anomalous metric, strongest first."""
    anomalies = []
    for name, values in metrics.items():
        z = zscore(values)
        if abs(z) >= threshold:
            base = baseline_window(values)
            anomalies.append({
                "metric": name,
                "direction": "up" if z > 0 else "down",
                "z_score": round(z, 1),
                "baseline_mean": round(float(base.mean()), 2),
                "recent_mean": round(float(values[-RECENT:].mean()), 2),
                "start_index": first_breach(values, threshold=threshold),
            })
    return sorted(anomalies, key=lambda a: -abs(a["z_score"]))
