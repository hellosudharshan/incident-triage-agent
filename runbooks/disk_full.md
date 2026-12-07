# Disk full

## Symptoms
- Writes fail with "No space left on device" (ENOSPC).
- Disk usage on the data or log volume is at or near 100%.
- Error rate rises for operations that write (uploads, block writes, logging).

## Likely causes
- Logs not rotated or rotated files not deleted.
- Data growth beyond the volume's capacity; old snapshots or temp files left behind.
- Replication or compaction producing more data than expected.

## Diagnosis
1. Find which mount is full (df) and which directories use the space (du).
2. Check log rotation and retention settings.
3. Check data growth trend over the last days.

## Mitigation
- Free space now: delete or compress old logs and temp files, then expand the volume or add capacity. For storage nodes, rebalance data to nodes with free space.

## Prevention
- Alert at 80% and 90% disk usage, enforce log retention, forecast growth.
