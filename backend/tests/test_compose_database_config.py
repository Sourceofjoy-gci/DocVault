"""Production Compose database capacity and transaction safeguards."""

from pathlib import Path

import yaml


COMPOSE_FILE = Path(__file__).resolve().parents[2] / "docker-compose.yml"


def test_postgres_connection_limit_and_idle_transaction_timeout_are_configured():
    compose = yaml.safe_load(COMPOSE_FILE.read_text())

    assert compose["services"]["postgres"]["command"] == [
        "postgres",
        "-c",
        "max_connections=500",
        "-c",
        "idle_in_transaction_session_timeout=900000",
    ]
