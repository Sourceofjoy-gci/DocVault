import json
import tempfile
import unittest
from pathlib import Path

from verify_promotion_refs import deployment_refs, verify_promotions


BACKEND = "ghcr.io/example/docuvault/backend@sha256:" + "a" * 64
FRONTEND = "ghcr.io/example/docuvault/frontend@sha256:" + "b" * 64
CLAMAV = "docker.io/clamav/clamav@sha256:" + "c" * 64
SOCKET_PROXY = "ghcr.io/example/docuvault/docker-socket-proxy@sha256:" + "d" * 64


class PromotionRefsTest(unittest.TestCase):
    def write_inputs(self, root: Path, *, celery: str = BACKEND) -> tuple[Path, Path]:
        env = root / "release.env"
        env.write_text(
            f"DOCUVAULT_BACKEND_REF={BACKEND}\n"
            f"DOCUVAULT_FRONTEND_REF={FRONTEND}\n"
            f"CLAMAV_IMAGE_REF={CLAMAV}\n"
            f"DOCKER_SOCKET_PROXY_IMAGE_REF={SOCKET_PROXY}\n",
            encoding="utf-8",
        )
        config = root / "compose.json"
        config.write_text(
            json.dumps({"services": {
                "api": {"image": BACKEND},
                "celery": {"image": celery},
                "frontend": {"image": FRONTEND},
                "clamav": {"image": CLAMAV},
                "docker-socket-proxy": {"image": SOCKET_PROXY},
            }}),
            encoding="utf-8",
        )
        return env, config

    def test_accepts_exact_shared_backend_digest(self):
        with tempfile.TemporaryDirectory() as directory:
            env, config = self.write_inputs(Path(directory))
            self.assertEqual(deployment_refs(env, config), (BACKEND, FRONTEND, CLAMAV, SOCKET_PROXY))

    def test_rejects_worker_drift(self):
        with tempfile.TemporaryDirectory() as directory:
            env, config = self.write_inputs(Path(directory), celery=BACKEND.replace("a" * 64, "c" * 64))
            with self.assertRaisesRegex(ValueError, "rendered deployment drift"):
                deployment_refs(env, config)

    def test_rejects_mutable_tag(self):
        with tempfile.TemporaryDirectory() as directory:
            env, config = self.write_inputs(Path(directory))
            env.write_text(
                "DOCUVAULT_BACKEND_REF=ghcr.io/example/backend:latest\n"
                f"DOCUVAULT_FRONTEND_REF={FRONTEND}\n"
                f"CLAMAV_IMAGE_REF={CLAMAV}\n"
                f"DOCKER_SOCKET_PROXY_IMAGE_REF={SOCKET_PROXY}\n",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(ValueError, "not an immutable registry digest"):
                deployment_refs(env, config)

    def test_rejects_environment_promotion_drift(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            staging_env, staging_config = self.write_inputs(root)
            production = root / "production"
            production.mkdir()
            production_env, production_config = self.write_inputs(production)
            changed = FRONTEND.replace("b" * 64, "d" * 64)
            production_env.write_text(
                f"DOCUVAULT_BACKEND_REF={BACKEND}\n"
                f"DOCUVAULT_FRONTEND_REF={changed}\n"
                f"CLAMAV_IMAGE_REF={CLAMAV}\n"
                f"DOCKER_SOCKET_PROXY_IMAGE_REF={SOCKET_PROXY}\n",
                encoding="utf-8",
            )
            config = json.loads(production_config.read_text(encoding="utf-8"))
            config["services"]["frontend"]["image"] = changed
            production_config.write_text(json.dumps(config), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "promotion drift"):
                verify_promotions(staging_env, staging_config, production_env, production_config)


if __name__ == "__main__":
    unittest.main()
