# Expired TLS certificate

## Symptoms
- TLS/SSL handshake failures; clients report "certificate has expired" (x509 errors).
- Error rate jumps suddenly to a very high level for HTTPS traffic.
- Nothing else changed: CPU, memory and deploys look normal.

## Likely causes
- Certificate renewal failed or was never automated.
- A renewed certificate was not deployed or the server was not reloaded.

## Diagnosis
1. Inspect the served certificate and its notAfter date (openssl s_client).
2. Check the renewal job logs (for example ACME / cert-manager).

## Mitigation
- Renew the certificate, deploy it, and reload the web server or load balancer.

## Prevention
- Automate renewal, alert 30 and 7 days before expiry.
