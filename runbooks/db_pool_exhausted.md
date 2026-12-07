# Database connection pool exhausted

## Symptoms
- Requests time out waiting to get a database connection from the pool.
- Pool metrics show all connections active, none idle, and many threads waiting.
- Latency rises sharply (requests wait for the pool timeout), then errors follow.

## Likely causes
- Slow queries holding connections for longer (missing index, lock contention).
- Connection leak: code paths that do not return connections to the pool.
- Pool size too small for current traffic, or the database hit its max connections.

## Diagnosis
1. Check slow-query log and active sessions on the database for long-running queries or locks.
2. Compare pool active/idle/waiting counts with normal.
3. Look for a recent deploy that changed query patterns or transaction handling.

## Mitigation
- Kill the long-running or blocking queries, restart the instances that leak connections, and temporarily increase the pool size if the database has headroom.

## Prevention
- Query timeouts, leak detection in the pool, indexes for hot queries, load tests.
