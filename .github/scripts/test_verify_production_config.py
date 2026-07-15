import copy
import unittest

from verify_production_config import BUNDLED, verify


class RenderedProductionConfigTests(unittest.TestCase):
    def model(self):
        environment = {key: f"/run/secrets/{key.lower()}" for key in (
            "DATABASE_URL_FILE", "REDIS_URL_FILE", "MINIO_SECRET_KEY_FILE",
            "OPENSEARCH_PASSWORD_FILE", "JWT_SECRET_KEY_FILE",
        )}
        hardened = {"security_opt": ["no-new-privileges:true"], "restart": "unless-stopped"}
        app = {
            "environment": environment,
            "depends_on": {"production-preflight": {"condition": "service_completed_successfully"}},
            "networks": {"application": None, "egress": None},
            **hardened,
        }
        services = {
            "production-preflight": {"security_opt": ["no-new-privileges:true"]},
            "api": {**copy.deepcopy(app), "healthcheck": {"test": ["CMD", "true"]}},
            "celery": copy.deepcopy(app),
            "celery-beat": copy.deepcopy(app),
            "frontend": {
                **hardened,
                "healthcheck": {"test": ["CMD", "true"]},
                "labels": {
                    "traefik.http.routers.docuvault.entrypoints": "websecure",
                    "traefik.http.routers.docuvault.tls": "true",
                    "traefik.http.routers.docuvault.tls.certresolver": "letsencrypt",
                },
            },
            "traefik": {
                **hardened,
                "ports": [{"published": "80", "target": 80}, {"published": "443", "target": 443}],
                "command": [
                    "--providers.docker.endpoint=tcp://docker-socket-proxy:2375",
                    "--entrypoints.web.http.redirections.entryPoint.to=websecure",
                    "--entrypoints.websecure.forwardedHeaders.insecure=false",
                    "--entrypoints.websecure.http.tls.options=modern@file",
                    "--certificatesresolvers.letsencrypt.acme.tlschallenge=true",
                ],
                "networks": {"edge": None, "docker-control": None},
                "volumes": ["/config:/etc/traefik/dynamic.yml:ro"],
            },
            "docker-socket-proxy": {
                **hardened,
                "networks": {"docker-control": None},
                "volumes": [{
                    "type": "bind", "source": "/var/run/docker.sock",
                    "target": "/var/run/docker.sock", "read_only": True,
                }],
            },
            "clamav": {**hardened},
        }
        return {"services": services, "networks": {
            "edge": {}, "application": {"internal": True}, "data": {"internal": True},
            "observability": {"internal": True}, "docker-control": {"internal": True}, "egress": {},
        }}

    def test_accepts_complete_production_boundary(self):
        verify(self.model())

    def test_rejects_secret_environment_value(self):
        model = self.model(); model["services"]["api"]["environment"]["REDIS_URL"] = "rediss://user:secret@redis"
        with self.assertRaisesRegex(ValueError, "REDIS_URL"): verify(model)

    def test_rejects_public_ports_on_internal_services(self):
        model = self.model(); model["services"]["postgres"] = {"ports": [{"published": "5432", "target": 5432}]}
        with self.assertRaisesRegex(ValueError, "postgres publishes"): verify(model)

    def test_rejects_ingress_missing_https_port(self):
        model = self.model(); model["services"]["traefik"]["ports"].pop()
        with self.assertRaisesRegex(ValueError, "exactly ports 80 and 443"): verify(model)

    def test_rejects_missing_ingress_control(self):
        model = self.model(); model["services"]["traefik"]["command"].pop(2)
        with self.assertRaisesRegex(ValueError, "forwardedHeaders"): verify(model)

    def test_rejects_public_application_network(self):
        model = self.model(); model["networks"]["application"]["internal"] = False
        with self.assertRaisesRegex(ValueError, "application network"): verify(model)

    def test_rejects_worker_without_egress(self):
        model = self.model(); del model["services"]["celery"]["networks"]["egress"]
        with self.assertRaisesRegex(ValueError, "application and egress"): verify(model)

    def test_rejects_bundled_service_enabled_by_default(self):
        model = self.model(); model["services"]["opensearch"] = {}
        with self.assertRaisesRegex(ValueError, "opensearch is enabled"): verify(model)

    def test_rejects_missing_healthcheck_or_hardening(self):
        model = self.model(); del model["services"]["frontend"]["healthcheck"]
        with self.assertRaisesRegex(ValueError, "healthcheck"): verify(model)

    def test_rejects_direct_docker_socket_on_ingress(self):
        model = self.model()
        model["services"]["traefik"]["volumes"].append("/var/run/docker.sock:/var/run/docker.sock:ro")
        with self.assertRaisesRegex(ValueError, "Docker socket"):
            verify(model)


if __name__ == "__main__":
    unittest.main()
