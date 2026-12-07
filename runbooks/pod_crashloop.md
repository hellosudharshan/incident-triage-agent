# Pod crash loop (CrashLoopBackOff)

## Symptoms
- Containers start, exit and are restarted repeatedly; the orchestrator shows back-off restarting.
- Restart count keeps increasing; readiness or liveness probes fail.
- Error rate rises because fewer healthy replicas serve traffic; CPU may drop as pods are down.

## Likely causes
- The process exits on startup: missing configuration, secret or environment variable.
- A dependency needed at startup is unreachable.
- Probe misconfiguration (wrong port/path, too short initial delay).
- Container killed for exceeding its memory limit (exit code 137).

## Diagnosis
1. Read the logs of the previous container instance and check the exit code.
2. Compare config and secrets with the last working version.
3. Check probe settings and recent infrastructure changes.

## Mitigation
- Roll back the config or image change that started the crash loop, or fix the missing configuration, then let the pods restart.
- If probes are wrong, relax them so healthy pods are not killed.

## Prevention
- Validate configuration at deploy time; use startup probes; alert on restart count.
