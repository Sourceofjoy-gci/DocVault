import pytest
from pydantic import ValidationError

from app.config import Settings


PRODUCTION = {
    "APP_ENV": "production",
    "DATABASE_URL": "postgresql+asyncpg://app_user:unique-db-password@db.internal:5432/docuvault?ssl=verify-full",
    "REDIS_URL": "rediss://app_user:unique-redis-password@redis.internal:6379/0?ssl_cert_reqs=required&ssl_check_hostname=true",
    "MINIO_ENDPOINT": "https://objects.internal",
    "MINIO_ACCESS_KEY": "docuvault-runtime",
    "MINIO_SECRET_KEY": "unique-object-password",
    "OPENSEARCH_ENDPOINT": "https://search.internal:9200",
    "OPENSEARCH_USERNAME": "docuvault-runtime",
    "OPENSEARCH_PASSWORD": "unique-search-password",
    "JWT_SECRET_KEY": "a-unique-production-signing-key-that-is-long-enough",
    "JWT_ALGORITHM": "HS256",
    "JWT_EXPIRATION_MINUTES": 30,
    "ALLOWED_HOSTS": "vault.example.org",
    "PUBLIC_REGISTRATION_ENABLED": False,
    "PUBLIC_REGISTRATION_ROLE": "viewer",
    "ABUSE_LIMITS_ENABLED": True,
    "TRUSTED_PROXY_CIDRS": "10.0.0.0/24,10.0.1.0/24",
    "MALWARE_SCAN_REQUIRED": True,
    "CLAMAV_HOST": "clamav",
    "CLAMAV_PORT": 3310,
}


def settings(**overrides):
    return Settings(_env_file=None, **(PRODUCTION | overrides))


@pytest.mark.parametrize(
    "name",
    [
        "DATABASE_URL",
        "REDIS_URL",
        "MINIO_ENDPOINT",
        "MINIO_ACCESS_KEY",
        "MINIO_SECRET_KEY",
        "OPENSEARCH_ENDPOINT",
        "OPENSEARCH_USERNAME",
        "OPENSEARCH_PASSWORD",
        "JWT_SECRET_KEY",
        "ALLOWED_HOSTS",
        "CLAMAV_HOST",
    ],
)
def test_production_rejects_missing_required_configuration(name):
    values = PRODUCTION.copy()
    values[name] = ""
    with pytest.raises(ValidationError, match=name):
        Settings(_env_file=None, **values)


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("JWT_SECRET_KEY", "changeme"),
        ("JWT_SECRET_KEY", "dev-secret-key-change-in-production"),
        ("MINIO_SECRET_KEY", "minioadmin"),
        ("DATABASE_URL", "postgresql+asyncpg://docuvault:docuvault@postgres:5432/docuvault"),
        ("ALLOWED_HOSTS", "*"),
        ("REDIS_URL", "redis://redis:6379/0"),
        ("MINIO_ENDPOINT", "minio:9000"),
        ("OPENSEARCH_ENDPOINT", "http://opensearch:9200"),
    ],
)
def test_production_rejects_development_or_insecure_values(name, value):
    with pytest.raises(ValidationError, match=name):
        settings(**{name: value})


def test_production_configuration_accepts_explicit_secure_values():
    configured = settings()
    assert configured.APP_ENV == "production"
    assert configured.allowed_hosts == ["vault.example.org"]


def test_production_requires_fail_closed_malware_scanning():
    with pytest.raises(ValidationError, match="MALWARE_SCAN_REQUIRED"):
        settings(MALWARE_SCAN_REQUIRED=False)


@pytest.mark.parametrize("cidrs", ["", "not-a-network", "10.0.0.0/24,", "0.0.0.0/0", "::/0"])
def test_production_rejects_missing_or_invalid_trusted_proxy_networks(cidrs):
    with pytest.raises(ValidationError, match="TRUSTED_PROXY_CIDRS"):
        settings(TRUSTED_PROXY_CIDRS=cidrs)


def test_development_defaults_are_available_only_in_development_mode():
    configured = Settings(_env_file=None)
    assert configured.APP_ENV == "development"
    assert configured.JWT_SECRET_KEY.startswith("dev-")
    assert configured.JWT_ALGORITHM == "HS256"


def test_production_requires_explicit_jwt_algorithm():
    with pytest.raises(ValidationError, match="JWT_ALGORITHM"):
        settings(JWT_ALGORITHM="")


def test_production_loads_sensitive_settings_from_files(tmp_path):
    values = PRODUCTION.copy()
    expected = {
        "DATABASE_URL": values.pop("DATABASE_URL"),
        "REDIS_URL": values.pop("REDIS_URL"),
        "MINIO_SECRET_KEY": values.pop("MINIO_SECRET_KEY"),
        "OPENSEARCH_PASSWORD": values.pop("OPENSEARCH_PASSWORD"),
        "JWT_SECRET_KEY": values.pop("JWT_SECRET_KEY"),
    }
    for name, secret in expected.items():
        path = tmp_path / name.lower()
        path.write_text(secret, encoding="utf-8")
        values[f"{name}_FILE"] = str(path)
    configured = Settings(_env_file=None, **values)
    for name, secret in expected.items():
        assert getattr(configured, name) == secret


@pytest.mark.parametrize("algorithm", ["none", "HS384", "RS256"])
def test_production_rejects_unapproved_jwt_algorithm(algorithm):
    with pytest.raises(ValidationError, match="JWT_ALGORITHM"):
        settings(JWT_ALGORITHM=algorithm)


@pytest.mark.parametrize("minutes", [0, 4, 61, 1440])
def test_production_rejects_unsafe_access_token_lifetime(minutes):
    with pytest.raises(ValidationError, match="JWT_EXPIRATION_MINUTES"):
        settings(JWT_EXPIRATION_MINUTES=minutes)


@pytest.mark.parametrize(
    "url",
    [
        "postgresql+asyncpg://app:password@db.internal:5432/vault",
        "postgresql://app:password@db.internal:5432/vault?ssl=disable",
        "postgresql+asyncpg://app:password@db.internal:5432/vault?ssl=require",
        "postgresql+asyncpg://app:password@db.internal:5432/vault?ssl=verify-ca",
    ],
)
def test_production_requires_database_transport_encryption(url):
    with pytest.raises(ValidationError, match="DATABASE_URL"):
        settings(DATABASE_URL=url)


@pytest.mark.parametrize("url", [
    "rediss://app:password@redis.internal:6379/0",
    "rediss://app:password@redis.internal:6379/0?ssl_cert_reqs=none",
    "rediss://app:password@redis.internal:6379/0?ssl_cert_reqs=required",
    "rediss://app:password@redis.internal:6379/0?ssl_cert_reqs=required&ssl_check_hostname=false",
])
def test_production_requires_redis_certificate_verification(url):
    with pytest.raises(ValidationError, match="REDIS_URL"):
        settings(REDIS_URL=url)


@pytest.mark.parametrize("hosts", ["localhost", "127.0.0.1", "*.example.org", "vault.example.org,*"])
def test_production_rejects_local_or_wildcard_allowed_hosts(hosts):
    with pytest.raises(ValidationError, match="ALLOWED_HOSTS"):
        settings(ALLOWED_HOSTS=hosts)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("MINIO_SECRET_KEY", "unique-db-password"),
        ("OPENSEARCH_PASSWORD", "unique-redis-password"),
        ("JWT_SECRET_KEY", "unique-object-password"),
    ],
)
def test_production_rejects_reused_service_credentials(field, value):
    with pytest.raises(ValidationError, match="reused credentials"):
        settings(**{field: value})
