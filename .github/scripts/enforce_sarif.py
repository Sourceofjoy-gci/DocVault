"""Fail a release when SARIF contains actionable warning/error results."""

from __future__ import annotations

import json
import sys
from pathlib import Path


BLOCKING_LEVELS = {"error", "warning"}


def blocking_results(document: dict) -> list[tuple[str, str]]:
    findings: list[tuple[str, str]] = []
    for run in document.get("runs", []):
        for result in run.get("results", []):
            level = result.get("level", "warning")
            if level in BLOCKING_LEVELS:
                findings.append((result.get("ruleId", "unknown-rule"), level))
    return findings


def enforce(directory: Path) -> None:
    sarif_files = sorted(directory.rglob("*.sarif"))
    if not sarif_files:
        raise ValueError("CodeQL produced no SARIF evidence")
    findings: list[tuple[str, str]] = []
    for sarif_file in sarif_files:
        findings.extend(blocking_results(json.loads(sarif_file.read_text(encoding="utf-8"))))
    if findings:
        summary = ", ".join(f"{rule} ({level})" for rule, level in findings[:20])
        raise ValueError(f"CodeQL release policy rejected {len(findings)} result(s): {summary}")


def main() -> None:
    enforce(Path(sys.argv[1]))
    print("CodeQL SARIF release policy passed")


if __name__ == "__main__":
    main()
