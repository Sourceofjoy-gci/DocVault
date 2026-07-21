from pathlib import Path

import pytest

from app.production_preflight import SECRET_FILES, validate_secret_files


def secret_files(tmp_path: Path) -> dict[str, str]:
    paths = {}
    for index, name in enumerate(("database", "redis", "minio", "search", "grafana", "keycloak", "jwt")):
        path = tmp_path / name
        path.write_text(f"unique-secret-{index}", encoding="utf-8")
        paths[name] = str(path)
    return paths


def test_preflight_accepts_present_unique_credentials(tmp_path):
    validate_secret_files(secret_files(tmp_path))


def test_preflight_rejects_missing_secret_without_printing_values(tmp_path):
    paths = secret_files(tmp_path)
    paths["database"] = str(tmp_path / "missing")
    with pytest.raises(RuntimeError, match="database") as error:
        validate_secret_files(paths)
    assert "unique-secret" not in str(error.value)


def test_preflight_rejects_duplicate_credentials_without_printing_value(tmp_path):
    paths = secret_files(tmp_path)
    Path(paths["redis"]).write_text("unique-secret-0", encoding="utf-8")
    with pytest.raises(RuntimeError, match="database, redis") as error:
        validate_secret_files(paths)
    assert "unique-secret-0" not in str(error.value)


def test_production_preflight_requires_runtime_not_bundled_admin_credentials():
    assert set(SECRET_FILES) == {"database", "redis", "minio_runtime", "opensearch_runtime", "jwt_signing"}
