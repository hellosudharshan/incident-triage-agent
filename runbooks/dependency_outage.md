# Downstream dependency outage

## Symptoms
- Calls to an upstream or downstream service fail with 502/503 or time out.
- Circuit breaker opens for that dependency.
- Our latency rises (waiting on timeouts) and error rate rises for features that need it.

## Likely causes
- The dependency (internal service or third-party API such as a payment gateway) is down or degraded.
- Network issue between us and the dependency.
- We are being throttled by the provider.

## Diagnosis
1. Check the dependency's status page or its own dashboards.
2. Confirm that only calls to that dependency are failing.
3. Check timeouts and retry settings so we are not making it worse.

## Mitigation
- Fail fast: keep the circuit breaker open, serve a degraded or cached response, and fail over to a secondary provider if one exists; escalate to the dependency's owners.

## Prevention
- Timeouts, retries with backoff and jitter, circuit breakers, fallbacks.
