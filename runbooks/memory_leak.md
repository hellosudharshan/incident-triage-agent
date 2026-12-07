# Memory leak

## Symptoms
- Memory usage climbs steadily over minutes or hours and does not come back down.
- Garbage collection runs more often and takes a growing share of CPU time ("GC overhead").
- Heap stays high even after a full GC; eventually OutOfMemoryError or the process is killed.
- Latency slowly creeps up because of GC pauses.

## Likely causes
- Unbounded in-memory cache or map that is never evicted.
- Objects kept alive by listeners, thread locals or static collections.
- A recent change that buffers whole request/response bodies.

## Diagnosis
1. Plot memory over the last few hours: a straight upward slope points to a leak, a sudden jump points to a traffic or payload change.
2. Take a heap dump (or use a memory profiler) and look for the class with the most retained size.
3. Check whether the slope started at a deploy.

## Mitigation
- Rolling restart of the affected instances to reclaim memory and buy time, then fix the leak.
- If a recent deploy introduced it, roll back.
- Temporarily raise the memory limit only if restarts are too frequent.

## Prevention
- Bound every cache (size or TTL), add memory-growth alerts, run soak tests before release.
