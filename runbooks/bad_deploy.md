# Bad deploy (regression after release)

## Symptoms
- Error rate jumps right after a deployment completes; often HTTP 500s.
- New exceptions (for example NullPointerException) that did not exist before.
- Logs mention the new release version alongside the errors.

## Likely causes
- A code bug in the new version that tests did not catch.
- Incompatible schema or API change between services.
- Feature flag or config shipped with the release.

## Diagnosis
1. Line up the start of the errors with the deployment timestamp.
2. Compare the new exceptions with the diff of the release.
3. Check if only instances running the new version are failing.

## Mitigation
- Roll back to the previous version immediately, then investigate the release offline.
- If rollback is not possible, disable the related feature flag.

## Prevention
- Canary or progressive delivery with automatic rollback on error-rate increase.
