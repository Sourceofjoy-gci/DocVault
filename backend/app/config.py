"""Application configuration from environment variables.

Development conveniences are defaults; production values are deliberately
validated as one unit so an unsafe process exits before the ASGI server starts.
"""

from ipaddress import ip_network
from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from urllib.parse import parse_qs, unquote, urlparse
from pathlib import Path


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    APP_ENV: str = "development"
    ALLOWED_HOSTS: str = "localhost,127.0.0.1,test,testserver"

    DATABASE_URL: str = "postgresql+asyncpg://docuvault:docuvault@postgres:5432/docuvault"
    DATABASE_URL_FILE: str = ""
    REDIS_URL: str = "redis://redis:6379/0"
    REDIS_URL_FILE: str = ""

    MINIO_ENDPOINT: str = "minio:9000"
    MINIO_ACCESS_KEY: str = "minioadmin"
    MINIO_SECRET_KEY: str = "minioadmin"
    MINIO_SECRET_KEY_FILE: str = ""
    MINIO_BUCKET: str = "docuvault"

    OPENSEARCH_ENDPOINT: str = "opensearch:9200"
    OPENSEARCH_USERNAME: str = ""
    OPENSEARCH_PASSWORD: str = ""
    OPENSEARCH_PASSWORD_FILE: str = ""
    OPENSEARCH_SEARCH_ENABLED: bool = True

    JWT_SECRET_KEY: str = "dev-secret-key-change-in-production"
    JWT_SECRET_KEY_FILE: str = ""
    JWT_ALGORITHM: str = ""
    JWT_EXPIRATION_MINUTES: int = 1440
    REFRESH_TOKEN_DAYS: int = 7
    PUBLIC_REGISTRATION_ENABLED: bool = True
    PUBLIC_REGISTRATION_ROLE: str = "editor"
    ABUSE_LIMITS_ENABLED: bool = False
    TRUSTED_PROXY_CIDRS: str = ""
    MALWARE_SCAN_REQUIRED: bool = False
    CLAMAV_HOST: str = ""
    CLAMAV_PORT: int = 3310
    CLAMAV_TIMEOUT_SECONDS: float = 30.0
    CLAMAV_MAX_STREAM_BYTES: int = 110 * 1024 * 1024

    API_V1_PREFIX: str = "/api/v1"

    @property
    def allowed_hosts(self) -> list[str]:
        return [host.strip() for host in self.ALLOWED_HOSTS.split(",") if host.strip()]

    @model_validator(mode="after")
    def validate_production(self) -> "Settings":
        if self.APP_ENV not in {"development", "test", "staging", "production"}:
            raise ValueError("APP_ENV must be development, test, staging, or production")
        if self.APP_ENV != "production":
            if not self.JWT_ALGORITHM:
                self.JWT_ALGORITHM = "HS256"
            return self

        file_backed = {
            "DATABASE_URL": self.DATABASE_URL_FILE,
            "REDIS_URL": self.REDIS_URL_FILE,
            "MINIO_SECRET_KEY": self.MINIO_SECRET_KEY_FILE,
            "OPENSEARCH_PASSWORD": self.OPENSEARCH_PASSWORD_FILE,
            "JWT_SECRET_KEY": self.JWT_SECRET_KEY_FILE,
        }
        for name, path in file_backed.items():
            if not path:
                continue
            try:
                value = Path(path).read_text(encoding="utf-8").strip()
            except OSError as exc:
                raise ValueError(f"{name}_FILE cannot be read") from exc
            if not value:
                raise ValueError(f"{name}_FILE is empty")
            setattr(self, name, value)

        required = (
            "DATABASE_URL", "REDIS_URL", "MINIO_ENDPOINT", "MINIO_ACCESS_KEY",
            "MINIO_SECRET_KEY", "OPENSEARCH_ENDPOINT", "OPENSEARCH_USERNAME",
            "OPENSEARCH_PASSWORD", "JWT_SECRET_KEY", "ALLOWED_HOSTS",
            "CLAMAV_HOST",
        )
        missing = [name for name in required if not str(getattr(self, name)).strip()]
        if missing:
            raise ValueError(f"production configuration missing: {', '.join(missing)}")

        unsafe: list[str] = []
        known_values = {
            "DATABASE_URL": ("docuvault:docuvault@",),
            "REDIS_URL": ("redis://redis:6379",),
            "MINIO_ENDPOINT": ("minio:9000",),
            "MINIO_SECRET_KEY": ("minioadmin", "docuvaultsecret"),
            "JWT_SECRET_KEY": ("changeme", "dev-secret"),
        }
        for name, markers in known_values.items():
            value = str(getattr(self, name)).lower()
            if any(marker in value for marker in markers):
                unsafe.append(name)
        if not self.REDIS_URL.startswith("rediss://"):
            unsafe.append("REDIS_URL")
        redis_tls = parse_qs(urlparse(self.REDIS_URL).query).get("ssl_cert_reqs", [""])[0].lower()
        if redis_tls not in {"required", "cert_required"}:
            unsafe.append("REDIS_URL")
        redis_hostname = parse_qs(urlparse(self.REDIS_URL).query).get("ssl_check_hostname", [""])[0].lower()
        if redis_hostname not in {"true", "1", "yes"}:
            unsafe.append("REDIS_URL")
        database = urlparse(self.DATABASE_URL)
        ssl_mode = parse_qs(database.query).get("ssl", [""])[0].lower()
        if database.scheme not in {"postgresql", "postgresql+asyncpg"} or ssl_mode != "verify-full":
            unsafe.append("DATABASE_URL")
        if not self.MINIO_ENDPOINT.startswith("https://"):
            unsafe.append("MINIO_ENDPOINT")
        if not self.OPENSEARCH_ENDPOINT.startswith("https://"):
            unsafe.append("OPENSEARCH_ENDPOINT")
        if any(
            host == "*"
            or "*" in host
            or host.lower() == "localhost"
            or host.startswith("127.")
            or host == "::1"
            for host in self.allowed_hosts
        ):
            unsafe.append("ALLOWED_HOSTS")
        if self.JWT_ALGORITHM != "HS256":
            unsafe.append("JWT_ALGORITHM")
        if not 5 <= self.JWT_EXPIRATION_MINUTES <= 60:
            unsafe.append("JWT_EXPIRATION_MINUTES")
        if self.PUBLIC_REGISTRATION_ENABLED:
            unsafe.append("PUBLIC_REGISTRATION_ENABLED")
        if self.PUBLIC_REGISTRATION_ROLE != "viewer":
            unsafe.append("PUBLIC_REGISTRATION_ROLE")
        if not self.ABUSE_LIMITS_ENABLED:
            unsafe.append("ABUSE_LIMITS_ENABLED")
        if not self.MALWARE_SCAN_REQUIRED:
            unsafe.append("MALWARE_SCAN_REQUIRED")
        if not 1 <= self.CLAMAV_PORT <= 65535:
            unsafe.append("CLAMAV_PORT")
        if not 1 <= self.CLAMAV_TIMEOUT_SECONDS <= 120:
            unsafe.append("CLAMAV_TIMEOUT_SECONDS")
        if self.CLAMAV_MAX_STREAM_BYTES < 100 * 1024 * 1024:
            unsafe.append("CLAMAV_MAX_STREAM_BYTES")
        if not self.TRUSTED_PROXY_CIDRS.strip():
            unsafe.append("TRUSTED_PROXY_CIDRS")
        else:
            try:
                for cidr in self.TRUSTED_PROXY_CIDRS.split(","):
                    network = ip_network(cidr.strip(), strict=False)
                    if network.prefixlen == 0:
                        raise ValueError("catch-all proxy networks are forbidden")
            except ValueError:
                unsafe.append("TRUSTED_PROXY_CIDRS")
        if len(self.JWT_SECRET_KEY) < 32:
            unsafe.append("JWT_SECRET_KEY")

        credentials = {
            "DATABASE_URL": unquote(database.password or ""),
            "REDIS_URL": unquote(urlparse(self.REDIS_URL).password or ""),
            "MINIO_SECRET_KEY": self.MINIO_SECRET_KEY,
            "OPENSEARCH_PASSWORD": self.OPENSEARCH_PASSWORD,
            "JWT_SECRET_KEY": self.JWT_SECRET_KEY,
        }
        populated = [(name, value) for name, value in credentials.items() if value]
        reused = sorted({
            name
            for name, value in populated
            if sum(value == other for _, other in populated) > 1
        })
        if reused:
            raise ValueError("reused credentials are forbidden: " + ", ".join(reused))
        if unsafe:
            raise ValueError(
                "unsafe production configuration: " + ", ".join(sorted(set(unsafe)))
            )
        return self


settings = Settings()
