#!/usr/bin/env python3
"""Verify independently rendered staging/production configs use one release digest set."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path


IMMUTABLE_REF = re.compile(r"^[a-z0-9.-]+(?::[0-9]+)?/[a-z0-9._/-]+@sha256:[0-9a-f]{64}$")


def read_env(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        key, separator, value = line.partition("=")
        if not separator or not key or not value:
            raise ValueError(f"{path}: invalid environment line: {line!r}")
        values[key] = value
    return values


def deployment_refs(env_path: Path, config_path: Path) -> tuple[str, str, str, str]:
    env = read_env(env_path)
    backend = env.get("DOCUVAULT_BACKEND_REF", "")
    frontend = env.get("DOCUVAULT_FRONTEND_REF", "")
    clamav = env.get("CLAMAV_IMAGE_REF", "")
    socket_proxy = env.get("DOCKER_SOCKET_PROXY_IMAGE_REF", "")
    for name, ref in (
        ("backend", backend),
        ("frontend", frontend),
        ("clamav", clamav),
        ("docker socket proxy", socket_proxy),
    ):
        if not IMMUTABLE_REF.fullmatch(ref):
            raise ValueError(f"{env_path}: {name} is not an immutable registry digest: {ref!r}")

    config = json.loads(config_path.read_text(encoding="utf-8"))
    services = config["services"]
    actual = {
        "api": services["api"]["image"],
        "celery": services["celery"]["image"],
        "frontend": services["frontend"]["image"],
        "clamav": services["clamav"]["image"],
        "docker-socket-proxy": services["docker-socket-proxy"]["image"],
    }
    expected = {
        "api": backend,
        "celery": backend,
        "frontend": frontend,
        "clamav": clamav,
        "docker-socket-proxy": socket_proxy,
    }
    if actual != expected:
        raise ValueError(f"{config_path}: rendered deployment drift: {actual!r} != {expected!r}")
    if "build" in services["api"] or "build" in services["celery"] or "build" in services["frontend"]:
        raise ValueError(f"{config_path}: production application services must not build locally")
    return backend, frontend, clamav, socket_proxy


def verify_promotions(
    staging_env: Path,
    staging_config: Path,
    production_env: Path,
    production_config: Path,
) -> tuple[str, str, str, str]:
    staging = deployment_refs(staging_env, staging_config)
    production = deployment_refs(production_env, production_config)
    if staging != production:
        raise ValueError(f"promotion drift: staging {staging!r} != production {production!r}")
    return staging


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--staging-env", type=Path, required=True)
    parser.add_argument("--staging-config", type=Path, required=True)
    parser.add_argument("--production-env", type=Path, required=True)
    parser.add_argument("--production-config", type=Path, required=True)
    args = parser.parse_args()

    refs = verify_promotions(
        args.staging_env,
        args.staging_config,
        args.production_env,
        args.production_config,
    )
    print(
        "promotion refs verified: "
        f"backend={refs[0]} frontend={refs[1]} clamav={refs[2]} socket_proxy={refs[3]}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
