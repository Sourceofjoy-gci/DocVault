# Production network and TLS gates

The production Compose overlay publishes only TCP 80 and 443 through Traefik.
Port 80 performs an HTTPS redirect; application, data, identity, search, and
observability services have no published host ports and use isolated Compose
networks. The public frontend denies API documentation, readiness details, and
metrics. Detailed dependency health remains available only inside the
application network; `/health` is the minimal container liveness endpoint.

The repository's PostgreSQL, MinIO, Redis, OpenSearch, Prometheus, Grafana, and
Keycloak containers are assigned to the explicit `bundled-nonproduction`
profile and are absent from the default production service set. Production uses
the externally managed TLS endpoints and runtime identities required by the
application configuration. The API and worker have a dedicated, non-published
`egress` network; the host/cloud firewall must allowlist only approved database,
cache, object-storage, search, identity, DNS, time, and update destinations.

Traefik requires the approved public hostname and ACME contact address, uses an
HTTPS-only application router, disables its dashboard, refuses unlabeled Docker
services, and applies the repository TLS policy. Nginx adds HSTS, CSP, framing,
MIME-sniffing, and referrer protections, constrains uploads/timeouts, and passes
the standard forwarded headers. Operators must restrict Docker socket access to
the deployment host and protect the ACME state volume as sensitive operational
state.

Traefik currently reads the Docker API through a read-only socket mount. This is
a named residual host-control risk: read-only access still exposes sensitive
container metadata and a Docker daemon vulnerability can affect the host. The
deployment owner must restrict host access and socket ACLs and should deploy an
approved least-privilege Docker socket proxy before production; acceptance or
remediation must be recorded in the release risk register.

## Infrastructure-dependent release gates

The release owner must attach staging evidence for all of the following; source
configuration alone does not satisfy these gates:

1. DNS resolves the approved hostname only to approved ingress addresses.
2. An external TCP/UDP scan confirms only the approved ingress ports are open;
   cloud firewalls, host firewalls, load balancers, and management planes expose
   no data, search, metrics, container-engine, or administration ports.
3. The issued certificate matches the hostname, chains to the approved trust
   store, renews automatically, and has expiry/renewal-failure alerting with a
   named owner.
4. The approved TLS scanner confirms modern protocols/ciphers and the HTTP test
   confirms redirect, HSTS, CSP, frame, MIME-sniffing, and referrer headers.
5. Unauthenticated requests to metrics, readiness details, API documentation,
   Traefik, Grafana, Prometheus, MinIO console, OpenSearch, and identity-provider
   administration are denied from outside the private administration path.
6. PostgreSQL, Redis, MinIO, and OpenSearch present hostname-valid certificate
   chains trusted by the backend image's operating-system CA store. PostgreSQL
   uses `ssl=verify-full`, Redis uses `ssl_cert_reqs=required` plus
   `ssl_check_hostname=true`, and the MinIO and
   OpenSearch clients retain their default/explicit verification. Private-CA
   endpoints are a launch blocker until a reviewed CA-bundle mount and explicit
   client configuration are implemented and tested; this deployment does not
   claim private-CA support.

Record scanner versions, timestamps, source addresses, target hostname/IPs,
redacted outputs, exceptions, owners, and expiry dates in the release record.
