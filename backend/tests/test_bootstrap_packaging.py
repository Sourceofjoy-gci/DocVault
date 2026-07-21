"""Production-runtime contract tests for the administrator bootstrap command."""

from pathlib import Path
import subprocess
import sys


BACKEND_ROOT = Path(__file__).resolve().parents[1]
REPOSITORY_ROOT = BACKEND_ROOT.parent


def test_bootstrap_command_is_importable_from_production_app_layout():
    result = subprocess.run(
        [sys.executable, "-m", "app.scripts.bootstrap_admin", "--help"],
        cwd=BACKEND_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert "Create DocuVault's first administrator exactly once" in result.stdout


def test_documented_bootstrap_command_matches_production_image_layout():
    dockerfile = (BACKEND_ROOT / "Dockerfile").read_text(encoding="utf-8")
    policy = (
        REPOSITORY_ROOT / "docs" / "production-readiness" / "identity-session-policy.md"
    ).read_text(encoding="utf-8")

    assert "COPY --chown=docuvault:docuvault app ./app" in dockerfile
    assert "RUN python -m app.scripts.bootstrap_admin --help" in dockerfile
    assert "python -m app.scripts.bootstrap_admin" in policy
    assert "python scripts/bootstrap_admin.py" not in policy
