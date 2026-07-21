"""Verify the rendered production Compose model contains no secret-bearing env."""

import json
import sys
from pathlib import Path


FORBIDDEN_ENV = {
    "DATABASE_URL", "REDIS_URL", "MINIO_SECRET_KEY", "OPENSEARCH_PASSWORD",
    "OPENSEARCH_INITIAL_ADMIN_PASSWORD", "JWT_SECRET_KEY", "POSTGRES_PASSWORD",
    "MINIO_ROOT_PASSWORD", "GF_SECURITY_ADMIN_PASSWORD", "KEYCLOAK_ADMIN_PASSWORD",
}
BUNDLED = {"postgres", "minio", "redis", "opensearch", "prometheus", "grafana", "keycloak"}


def _networks(service: dict) -> set[str]:
    value = service.get("networks") or {}
    return set(value if isinstance(value, list) else value.keys())


def verify(model: dict) -> None:
    services = model["services"]
    for required in ("traefik", "docker-socket-proxy", "frontend", "api", "celery", "celery-beat", "production-preflight", "clamav"):
        if required not in services:
            raise ValueError(f"required production service missing: {required}")
    allowed_published = {"traefik": {80, 443}}
    for service_name, service in services.items():
        published = {
            int(port.get("published")) for port in (service.get("ports") or [])
            if isinstance(port, dict) and port.get("published") is not None
        }
        if published - allowed_published.get(service_name, set()):
            raise ValueError(f"{service_name} publishes non-ingress ports: {sorted(published)}")
    ingress = services["traefik"]
    ingress_ports = {int(port.get("published")) for port in (ingress.get("ports") or []) if isinstance(port, dict)}
    if ingress_ports != {80, 443}:
        raise ValueError("traefik must publish exactly ports 80 and 443")
    command = "\n".join(ingress.get("command") or [])
    for control in ("redirections.entryPoint.to=websecure", "forwardedHeaders.insecure=false", "http.tls.options=modern@file", "certificatesresolvers.letsencrypt"):
        if control not in command:
            raise ValueError(f"traefik ingress control missing: {control}")
    if "providers.docker.endpoint=tcp://docker-socket-proxy:2375" not in command:
        raise ValueError("traefik must use the restricted Docker socket proxy")
    ingress_volumes = "\n".join(str(volume) for volume in (ingress.get("volumes") or []))
    if "docker.sock" in ingress_volumes:
        raise ValueError("traefik must not mount the Docker socket directly")
    proxy = services["docker-socket-proxy"]
    proxy_volumes = proxy.get("volumes") or []
    has_read_only_socket = any(
        volume == "/var/run/docker.sock:/var/run/docker.sock:ro"
        or (
            isinstance(volume, dict)
            and volume.get("source") == "/var/run/docker.sock"
            and volume.get("target") == "/var/run/docker.sock"
            and volume.get("read_only") is True
        )
        for volume in proxy_volumes
    )
    if not has_read_only_socket:
        raise ValueError("Docker socket proxy requires a read-only daemon socket")
    labels = services["frontend"].get("labels") or {}
    label_text = "\n".join(f"{k}={v}" for k, v in labels.items()) if isinstance(labels, dict) else "\n".join(labels)
    for control in ("entrypoints=websecure", "tls=true", "tls.certresolver=letsencrypt"):
        if control not in label_text:
            raise ValueError(f"frontend TLS router control missing: {control}")
    for service_name, service in services.items():
        environment = service.get("environment") or {}
        exposed = sorted(FORBIDDEN_ENV.intersection(environment))
        if exposed:
            raise ValueError(f"{service_name} exposes secret environment keys: {', '.join(exposed)}")
    for service_name in ("api", "celery", "celery-beat"):
        service = services[service_name]
        depends = service.get("depends_on") or {}
        if (depends.get("production-preflight") or {}).get("condition") != "service_completed_successfully":
            raise ValueError(f"{service_name} is not blocked by production-preflight")
        for key in ("DATABASE_URL_FILE", "REDIS_URL_FILE", "MINIO_SECRET_KEY_FILE", "OPENSEARCH_PASSWORD_FILE", "JWT_SECRET_KEY_FILE"):
            if not str((service.get("environment") or {}).get(key, "")).startswith("/run/secrets/"):
                raise ValueError(f"{service_name} does not use a mounted path for {key}")
        if _networks(service) != {"application", "egress"}:
            raise ValueError(f"{service_name} must use only application and egress networks")
    for service_name in BUNDLED:
        if service_name in services:
            raise ValueError(f"{service_name} is enabled in the default production service set")
    for service_name in ("api", "frontend"):
        if not services[service_name].get("healthcheck"):
            raise ValueError(f"{service_name} requires a production healthcheck")
    for service_name in ("api", "celery", "celery-beat", "frontend", "production-preflight", "traefik", "docker-socket-proxy", "clamav"):
        service = services[service_name]
        if service_name != "production-preflight" and service.get("restart") != "unless-stopped":
            raise ValueError(f"{service_name} requires restart policy")
        if "no-new-privileges:true" not in (service.get("security_opt") or []):
            raise ValueError(f"{service_name} requires no-new-privileges")
    networks = model.get("networks") or {}
    for name in ("application",):
        if not networks.get(name, {}).get("internal"):
            raise ValueError(f"{name} network must be internal")
    for name in ("data", "observability"):
        if name in networks and not networks[name].get("internal"):
            raise ValueError(f"{name} network must be internal")
    if not networks.get("docker-control", {}).get("internal"):
        raise ValueError("docker-control network must be internal")
    if networks.get("egress", {}).get("internal"):
        raise ValueError("egress network must permit outbound connectivity")


def main() -> None:
    source = sys.argv[1]
    content = sys.stdin.read() if source == "-" else Path(source).read_text(encoding="utf-8")
    model = json.loads(content)
    verify(model)
    print("Rendered production Compose secret policy passed")


if __name__ == "__main__":
    main()
