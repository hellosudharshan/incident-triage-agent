# CPU saturation

## Symptoms
- CPU usage near 100% on the service while request volume is roughly normal.
- Worker or thread pools are exhausted and requests queue up.
- p95 latency rises sharply; the container may be CPU-throttled.

## Likely causes
- An inefficient code path (hot loop, expensive regex, N+1 work) triggered by certain inputs.
- A background job competing with request handling.
- CPU limit set too low for the workload.

## Diagnosis
1. Confirm request rate is normal (if it is much higher, see the traffic spike runbook).
2. Take a CPU profile or flame graph to find the hot function.
3. Check throttling counters and recent deploys.

## Mitigation
- Scale out horizontally (add replicas) to spread the load, and stop or reschedule any heavy background job.
- Roll back if a recent release introduced the hot path.

## Prevention
- Load test new code paths, set sensible CPU requests/limits, alert on throttling.
