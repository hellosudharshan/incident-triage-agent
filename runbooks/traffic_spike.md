# Traffic spike

## Symptoms
- Request rate several times above normal for an endpoint.
- Rate limiter returns 429 Too Many Requests; CPU and latency rise together.
- Autoscaler hits its maximum number of replicas.

## Likely causes
- Legitimate surge (marketing campaign, sale, viral event).
- A misbehaving client retrying in a tight loop.
- Bot traffic or credential-stuffing on login endpoints.

## Diagnosis
1. Break traffic down by client, IP range and endpoint.
2. Check whether the extra traffic is real users or a single client.
3. Check autoscaler limits and current capacity.

## Mitigation
- Raise the autoscaler maximum and add capacity; block or rate-limit the abusive client or IP range at the edge.

## Prevention
- Capacity planning for known events, per-client rate limits, retry with backoff in clients.
