"""Fail CI when JUnit results contain failures or unapproved skipped tests."""

from __future__ import annotations

import argparse
import sys
import xml.etree.ElementTree as ET
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("report", type=Path)
    parser.add_argument("--allowed-skip", action="append", default=[])
    args = parser.parse_args()

    root = ET.parse(args.report).getroot()
    failures = root.findall(".//failure")
    errors = root.findall(".//error")
    skipped = []
    for case in root.findall(".//testcase"):
        if case.find("skipped") is not None:
            identity = "::".join(
                part for part in (case.get("classname"), case.get("name")) if part
            )
            skipped.append(identity)

    unexpected = sorted(set(skipped) - set(args.allowed_skip))
    missing = sorted(set(args.allowed_skip) - set(skipped))
    if failures or errors or unexpected or missing:
        print(
            f"JUnit gate failed: failures={len(failures)}, errors={len(errors)}, "
            f"unexpected_skips={unexpected}, missing_expected_skips={missing}",
            file=sys.stderr,
        )
        return 1

    print(f"JUnit gate passed with {len(skipped)} explicitly approved skip(s).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
