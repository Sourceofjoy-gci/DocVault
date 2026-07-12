import pathlib
import unittest


ROOT = pathlib.Path(__file__).resolve().parents[2]


class ProductionNginxTests(unittest.TestCase):
    def test_security_headers_proxy_protocol_and_private_routes(self):
        for path in (ROOT / "nginx.conf", ROOT / "frontend" / "nginx.conf"):
            config = path.read_text(encoding="utf-8")
            for value in ("Strict-Transport-Security", "Content-Security-Policy", "X-Frame-Options", "X-Content-Type-Options", "Referrer-Policy"):
                self.assertIn(value, config, path)
            self.assertIn("X-Forwarded-Proto $http_x_forwarded_proto", config, path)
            self.assertNotIn("X-Forwarded-Proto $scheme", config, path)
            for route in ("docs", "redoc", "openapi", "metrics", "ready"):
                self.assertIn(route, config, path)
            self.assertIn("(?:/|$)", config, path)


if __name__ == "__main__":
    unittest.main()
