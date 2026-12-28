#!/usr/bin/env python3
"""Summarise an agent test run and fail when any assertion failed.

Reads the JSON that `sf agent test run --json` (or `sf agent test results --json`)
prints, writes a Markdown table to stdout (and to the GitHub job summary when
GITHUB_STEP_SUMMARY is set) and exits:

  0  every test case passed every assertion
  1  at least one assertion failed, or the run did not complete
  2  the input is not an agent test result

Usage:
  sf agent test run --api-name Account_Assistant_Tests --wait 20 --json --target-org agentforce-dev > runs/agent-tests.json
  python scripts/agent_test_summary.py runs/agent-tests.json

On Windows PowerShell, set the console to UTF-8 first so accents survive the `>`:
  [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new()
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

PASS_VALUES = {"PASS", "PASSED", "SUCCESS"}


class NotAResult(Exception):
    pass


def read_text(path: Path) -> str:
    """Windows PowerShell's `>` writes UTF-16 with a BOM; elsewhere the file is UTF-8."""
    raw = path.read_bytes()
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16")
    return raw.decode("utf-8-sig", errors="replace")


def load(text: str) -> dict:
    start = text.find("{")
    if start < 0:
        raise NotAResult("no JSON found")
    try:
        envelope = json.loads(text[start:])
    except ValueError as exc:
        raise NotAResult(f"invalid JSON: {exc}") from None
    result = envelope.get("result") if isinstance(envelope, dict) else None
    if not isinstance(result, dict) or not isinstance(result.get("testCases"), list):
        raise NotAResult("no result.testCases in the JSON")
    return result


def case_rows(result: dict) -> list[dict]:
    rows = []
    for i, case in enumerate(result["testCases"], start=1):
        inputs = case.get("inputs") or {}
        utterance = inputs.get("utterance") or case.get("utterance") or ""
        checks = []
        for r in case.get("testResults") or []:
            outcome = str(r.get("result") or "").upper()
            checks.append({
                "name": r.get("name") or r.get("metricLabel") or "assertion",
                "passed": outcome in PASS_VALUES,
                "expected": r.get("expectedValue"),
                "actual": r.get("actualValue"),
            })
        rows.append({
            "number": case.get("testNumber") or case.get("number") or i,
            "utterance": utterance,
            "checks": checks,
            "passed": bool(checks) and all(c["passed"] for c in checks),
        })
    return rows


def cell(value) -> str:
    text = "" if value is None else str(value)
    return text.replace("|", "\\|").replace("\n", " ")[:160]


def render(result: dict, rows: list[dict]) -> str:
    passed = sum(r["passed"] for r in rows)
    lines = [
        "## Agent tests: Account_Assistant",
        "",
        f"Status: {result.get('status', 'unknown')} · {passed} of {len(rows)} test cases passed",
        "",
        f"Run {result.get('runId', 'unknown')} · started {result.get('startTime', 'unknown')} · "
        f"ended {result.get('endTime', 'unknown')}",
        "",
        "| # | Utterance | Result | Failed checks |",
        "| --- | --- | --- | --- |",
    ]
    for r in rows:
        failed = [c for c in r["checks"] if not c["passed"]]
        detail = "; ".join(f"{c['name']}: expected {cell(c['expected'])}, got {cell(c['actual'])}" for c in failed)
        if not r["checks"]:
            detail = "no assertions returned"
        lines.append(f"| {r['number']} | {cell(r['utterance'])} | {'pass' if r['passed'] else 'FAIL'} | {detail} |")
    return "\n".join(lines) + "\n"


def verdict(result: dict, rows: list[dict]) -> int:
    status = str(result.get("status") or "").upper()
    if status and status not in {"COMPLETED", "SUCCESS"}:
        return 1
    if not rows or not all(r["passed"] for r in rows):
        return 1
    return 0


def main(argv: list[str]) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    if len(argv) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    try:
        result = load(read_text(Path(argv[1])))
    except (OSError, NotAResult) as exc:
        print(f"[agent_test_summary] {exc}", file=sys.stderr)
        return 2
    rows = case_rows(result)
    report = render(result, rows)
    print(report)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as fh:
            fh.write(report)
    return verdict(result, rows)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
