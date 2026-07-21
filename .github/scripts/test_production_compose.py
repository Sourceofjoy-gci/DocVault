import pathlib
import re
import unittest


ROOT = pathlib.Path(__file__).resolve().parents[2]
PRODUCTION = (ROOT / "docker-compose.production.yml").read_text(encoding="utf-8")


class ProductionComposeTests(unittest.TestCase):
    def test_runtime_secrets_are_required_without_fallbacks(self):
        required = {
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

    def test_inactive_bundled_profile_has_no_production_bootstrap_contract(self):
        self.assertNotIn('DISABLE_SECURITY_PLUGIN: "true"', PRODUCTION)
        for name in ("POSTGRES_PASSWORD_FILE", "MINIO_ROOT_PASSWORD_FILE", "REDIS_PASSWORD_FILE", "OPENSEARCH_ADMIN_PASSWORD_FILE", "GRAFANA_ADMIN_PASSWORD_FILE", "KEYCLOAK_ADMIN_PASSWORD_FILE"):
            self.assertNotIn(f"${{{name}:?", PRODUCTION, name)

    def test_production_declares_environment_mode(self):
        self.assertIn("APP_ENV: production", PRODUCTION)
        self.assertIn("<<: *production_backend_environment", PRODUCTION)

    def test_application_environment_contains_only_secret_file_paths(self):
        for name in ("DATABASE_URL", "REDIS_URL", "MINIO_SECRET_KEY", "OPENSEARCH_PASSWORD", "JWT_SECRET_KEY"):
            self.assertIn(f"      {name}_FILE: /run/secrets/", PRODUCTION)

    def test_preflight_blocks_api_and_worker(self):
        self.assertIn("production-preflight:", PRODUCTION)
        self.assertGreaterEqual(PRODUCTION.count("condition: service_completed_successfully"), 2)
        self.assertNotIn("OPENSEARCH_INITIAL_ADMIN_PASSWORD: ${", PRODUCTION)

    def test_production_exposes_only_ingress_and_enforces_https(self):
        self.assertIn('published: "443"', PRODUCTION)
        self.assertIn('published: "80"', PRODUCTION)
        self.assertIn("web.http.redirections.entryPoint.to=websecure", PRODUCTION)
        self.assertIn("tls.certresolver=letsencrypt", PRODUCTION)

    def test_internal_services_have_no_published_ports(self):
        for service in ("postgres", "minio", "redis", "opensearch", "api", "prometheus", "grafana", "keycloak"):
            block = re.search(rf"(?ms)^  {service}:\n(.*?)(?=^  [a-z][a-z0-9-]*:|\Z)", PRODUCTION).group(1)
            self.assertIn("ports: !reset []", block, service)

    def test_proxy_and_container_hardening_are_declared(self):
        self.assertIn("no-new-privileges:true", PRODUCTION)
        self.assertIn("cap_drop:", PRODUCTION)
        self.assertIn("read_only: true", PRODUCTION)
        self.assertIn("internal: true", PRODUCTION)
        self.assertIn("resources:", PRODUCTION)
        self.assertIn("--providers.file.filename=/etc/traefik/dynamic.yml", PRODUCTION)

    def test_bundled_platform_services_are_disabled_by_default(self):
        for service in ("postgres", "minio", "redis", "opensearch", "prometheus", "grafana", "keycloak"):
            block = re.search(rf"(?ms)^  {service}:\n(.*?)(?=^  [a-z][a-z0-9-]*:|\Z)", PRODUCTION).group(1)
            self.assertIn("profiles: [bundled-nonproduction]", block, service)

    def test_application_has_explicit_egress_and_trusted_proxy_settings(self):
        self.assertGreaterEqual(PRODUCTION.count("networks: [application, egress]"), 2)
        self.assertIn("--entrypoints.websecure.forwardedHeaders.insecure=false", PRODUCTION)
        self.assertIn("TRUSTED_PROXY_CIDRS: ${TRUSTED_PROXY_CIDRS:?", PRODUCTION)


if __name__ == "__main__":
    unittest.main()
