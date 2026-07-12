import unittest

from verify_production_config import verify


class RenderedProductionConfigTests(unittest.TestCase):
    def model(self):
        environment = {
            "DATABASE_URL_FILE": "/run/secrets/database_url",
            "REDIS_URL_FILE": "/run/secrets/redis_url",
            "MINIO_SECRET_KEY_FILE": "/run/secrets/minio",
            "OPENSEARCH_PASSWORD_FILE": "/run/secrets/search",
            "JWT_SECRET_KEY_FILE": "/run/secrets/jwt",
        }
        gated = {"depends_on": {"production-preflight": {"condition": "service_completed_successfully"}}}
        return {"services": {"api": {"environment": environment, **gated}, "celery": {"environment": environment, **gated}}}

    def test_accepts_file_backed_rendered_environment(self):
        verify(self.model())

    def test_rejects_rendered_secret_environment_value(self):
        model = self.model()
        model["services"]["api"]["environment"]["REDIS_URL"] = "rediss://user:secret@redis"
        with self.assertRaisesRegex(ValueError, "REDIS_URL"):
            verify(model)


if __name__ == "__main__":
    unittest.main()
