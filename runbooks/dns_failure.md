# DNS resolution failure

## Symptoms
- Errors such as ENOTFOUND, "Name or service not known", "Temporary failure in name resolution", UnknownHostException.
- Many different dependencies fail at once because their hostnames cannot be resolved.
- Error rate jumps; latency rises when lookups time out.

## Likely causes
- DNS server or cluster DNS (for example CoreDNS) is down or overloaded.
- A DNS record was deleted or changed.
- Network policy blocking traffic to the resolver.

## Diagnosis
1. Run nslookup/dig for the failing hostnames from an affected host.
2. Check health and logs of the DNS servers.
3. Check recent DNS record or network policy changes.

## Mitigation
- Restore the DNS service or record (scale up / restart the cluster DNS, revert the record change); as a stop-gap, use cached or static entries for critical dependencies.

## Prevention
- Redundant resolvers, DNS caching, monitoring of resolution errors.
