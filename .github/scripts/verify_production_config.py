"""Verify the rendered production Compose model contains no secret-bearing env."""

import json
import sys
from pathlib import Path


FORBIDDEN_ENV = {
    "DATABASE_URL", "REDIS_URL", "MINIO_SECRET_KEY", "OPENSEARCH_PASSWORD",
    "OPENSEARCH_INITIAL_ADMIN_PASSWORD", "JWT_SECRET_KEY", "POSTGRES_PASSWORD",
    "MINIO_ROOT_PASSWORD", "GF_SECURITY_ADMIN_PASSWORD", "KEYCLOAK_ADMIN_PASSWORD",
}


def verify(model: dict) -> None:
    services = model["services"]
    for service_name, service in services.items():
        environment = service.get("environment") or {}
        exposed = sorted(FORBIDDEN_ENV.intersection(environment))
        if exposed:
            raise ValueError(f"{service_name} exposes secret environment keys: {', '.join(exposed)}")
    for service_name in ("api", "celery"):
        service = services[service_name]
        depends = service.get("depends_on") or {}
        if (depends.get("production-preflight") or {}).get("condition") != "service_completed_successfully":
            raise ValueError(f"{service_name} is not blocked by production-preflight")
        for key in ("DATABASE_URL_FILE", "REDIS_URL_FILE", "MINIO_SECRET_KEY_FILE", "OPENSEARCH_PASSWORD_FILE", "JWT_SECRET_KEY_FILE"):
            if not str((service.get("environment") or {}).get(key, "")).startswith("/run/secrets/"):
                raise ValueError(f"{service_name} does not use a mounted path for {key}")


def main() -> None:
    source = sys.argv[1]
    content = sys.stdin.read() if source == "-" else Path(source).read_text(encoding="utf-8")
    model = json.loads(content)
    verify(model)
    print("Rendered production Compose secret policy passed")


if __name__ == "__main__":
    main()
