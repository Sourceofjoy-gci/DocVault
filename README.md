# DocuVault

Self-hosted, open-source, Docker-based enterprise document repository and collaboration platform.

## Documentation

- [Application Guide](docs/application-guide.md): detailed feature guide and architecture overview.

## Prerequisites

- Docker 24.0+
- Docker Compose v2.20+

## Quick Start

```bash
cp .env.example .env
docker compose up -d --wait
```

## Default Credentials (Local Dev)

- No default administrator credential is installed. Production uses the audited one-time bootstrap procedure in `docs/production-readiness/identity-session-policy.md`.
- MinIO Console: docuvault / docuvaultsecret
- Grafana: admin / admin
- Keycloak: admin / admin123 (if enabled)

## Service Ports

| Service | URL |
|---------|-----|
| API | http://localhost:8001 |
| API Docs | http://localhost:8001/docs |
| MinIO Console | http://localhost:9011 |
| Traefik | http://localhost:80 |
| Prometheus | http://localhost:9091 |
| Grafana | http://localhost:3001 |
| Keycloak | http://localhost:8080 (optional) |

## Development

For development with live code reloading:

```bash
docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d --wait
```

## Stopping

```bash
docker compose down
```
