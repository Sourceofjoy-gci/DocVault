import pathlib
import unittest


ROOT = pathlib.Path(__file__).resolve().parents[2]
PRODUCTION = (ROOT / "docker-compose.production.yml").read_text(encoding="utf-8")


class ProductionComposeTests(unittest.TestCase):
    def test_runtime_secrets_are_required_without_fallbacks(self):
        required = {
            "POSTGRES_PASSWORD_FILE",
            "MINIO_ROOT_USER",
            "MINIO_ROOT_PASSWORD_FILE",
            "REDIS_PASSWORD_FILE",
            "REDIS_TLS_CA_FILE",
            "REDIS_TLS_CERT_FILE",
            "REDIS_TLS_KEY_FILE",
            "OPENSEARCH_ADMIN_PASSWORD_FILE",
            "OPENSEARCH_HEALTHCHECK_CONFIG_FILE",
            "GRAFANA_ADMIN_USER",
            "GRAFANA_ADMIN_PASSWORD_FILE",
            "KEYCLOAK_ADMIN_USER",
            "KEYCLOAK_ADMIN_PASSWORD_FILE",
            "DATABASE_URL_FILE",
            "REDIS_URL_FILE",
            "MINIO_ENDPOINT",
            "MINIO_ACCESS_KEY",
            "MINIO_SECRET_KEY_FILE",
            "OPENSEARCH_ENDPOINT",
            "OPENSEARCH_USERNAME",
            "OPENSEARCH_PASSWORD_FILE",
            "JWT_SECRET_KEY_FILE",
            "ALLOWED_HOSTS",
        }
        for name in required:
            self.assertIn(f"${{{name}:?", PRODUCTION, name)

    def test_production_does_not_disable_opensearch_security(self):
        self.assertNotIn('DISABLE_SECURITY_PLUGIN: "true"', PRODUCTION)
        self.assertIn('DISABLE_SECURITY_PLUGIN: "false"', PRODUCTION)

    def test_production_declares_environment_mode(self):
        self.assertIn("APP_ENV: production", PRODUCTION)
        self.assertIn("<<: *production_backend_environment", PRODUCTION)

    def test_redis_secret_never_appears_in_command_arguments(self):
        self.assertNotIn("REDIS_PASSWORD:?", PRODUCTION)
        self.assertNotIn("--requirepass", PRODUCTION)
        self.assertIn("/run/secrets/redis_password", PRODUCTION)
        self.assertIn("redis-server /tmp/redis-production.conf", PRODUCTION)

    def test_production_healthchecks_authenticate_over_tls_from_secret_files(self):
        self.assertIn("REDISCLI_AUTH=", PRODUCTION)
        self.assertIn("redis-cli --tls", PRODUCTION)
        self.assertIn("curl --config /run/secrets/opensearch_healthcheck", PRODUCTION)
        self.assertNotIn("OPENSEARCH_ADMIN_PASSWORD} ", PRODUCTION)

    def test_application_environment_contains_only_secret_file_paths(self):
        for name in ("DATABASE_URL", "REDIS_URL", "MINIO_SECRET_KEY", "OPENSEARCH_PASSWORD", "JWT_SECRET_KEY"):
            self.assertIn(f"      {name}_FILE: /run/secrets/", PRODUCTION)

    def test_preflight_blocks_api_and_worker_and_redis_is_non_root(self):
        self.assertIn("production-preflight:", PRODUCTION)
        self.assertGreaterEqual(PRODUCTION.count("condition: service_completed_successfully"), 2)
        self.assertIn('user: "999:999"', PRODUCTION)
        self.assertNotIn("OPENSEARCH_INITIAL_ADMIN_PASSWORD: ${", PRODUCTION)


if __name__ == "__main__":
    unittest.main()
