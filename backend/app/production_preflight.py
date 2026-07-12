"""Fail-closed validation for production secret material.

This process deliberately reports secret *names* only. It runs to completion
before API or worker containers are allowed to start.
"""

import os
from pathlib import Path


SECRET_FILES = {
    "database": "/run/secrets/postgres_password",
    "redis": "/run/secrets/redis_password",
    "minio_root": "/run/secrets/minio_root_password",
    "minio_runtime": "/run/secrets/minio_runtime_password",
    "opensearch_admin": "/run/secrets/opensearch_admin_password",
    "opensearch_runtime": "/run/secrets/opensearch_runtime_password",
    "grafana_admin": "/run/secrets/grafana_admin_password",
    "keycloak_admin": "/run/secrets/keycloak_admin_password",
    "jwt_signing": "/run/secrets/jwt_signing_key",
}


def validate_secret_files(paths: dict[str, str] = SECRET_FILES) -> None:
    values: dict[str, str] = {}
    missing: list[str] = []
    for name, path in paths.items():
        try:
            value = Path(path).read_text(encoding="utf-8").strip()
        except OSError:
            value = ""
        if not value:
            missing.append(name)
        else:
            values[name] = value
    if missing:
        raise RuntimeError("missing or empty production secrets: " + ", ".join(sorted(missing)))

    duplicates = sorted({
        name
        for name, value in values.items()
        if sum(value == other for other in values.values()) > 1
    })
    if duplicates:
        raise RuntimeError("production credentials must be unique: " + ", ".join(duplicates))


def main() -> None:
    if os.getenv("APP_ENV") != "production":
        raise RuntimeError("production preflight requires APP_ENV=production")
    validate_secret_files()
    print("Production secret preflight passed")


if __name__ == "__main__":
    main()
