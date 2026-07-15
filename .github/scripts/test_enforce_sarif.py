import json
import tempfile
import unittest
from pathlib import Path

from enforce_sarif import enforce


class SarifPolicyTests(unittest.TestCase):
    def write_sarif(self, root: Path, results: list[dict]) -> None:
        (root / "results.sarif").write_text(
            json.dumps({"version": "2.1.0", "runs": [{"results": results}]}),
            encoding="utf-8",
        )

    def test_accepts_empty_results(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.write_sarif(root, [])
            enforce(root)

    def test_rejects_warning_result(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.write_sarif(root, [{"ruleId": "py/test", "level": "warning"}])
            with self.assertRaisesRegex(ValueError, "py/test"):
                enforce(root)

    def test_rejects_missing_evidence(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(ValueError, "no SARIF"):
                enforce(Path(directory))


if __name__ == "__main__":
    unittest.main()
