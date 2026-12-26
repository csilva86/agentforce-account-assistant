#!/usr/bin/env python3
"""M0 gate: prove the project org is the right one, is not production, and
exposes the Agentforce metadata types.

Read-only. It runs two `sf` commands, both through the guard hook first:

  sf data query  (Organization: Id, OrganizationType, IsSandbox)
  sf org list metadata-types

and writes the verdict to runs/org-check.json (git-ignored).

Exit codes:
  0  PASS          right org, not production, Agentforce types present
  1  FAIL          wrong org or production: stop the project here
  2  INCONCLUSIVE  the CLI failed or some Agentforce types are missing

Usage:
  python scripts/check_org.py
"""

from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG_FILE = "project.config.json"
HOOK = ROOT / ".claude" / "hooks" / "guard_sf.py"
TIMEOUT_SECONDS = 180

PASS, FAIL, INCONCLUSIVE = 0, 1, 2
VERDICTS = {PASS: "PASS", FAIL: "FAIL", INCONCLUSIVE: "INCONCLUSIVE"}

ORG_QUERY = "SELECT Id, OrganizationType, IsSandbox, InstanceName FROM Organization"


class CheckError(Exception):
    pass


# --------------------------------------------------------------------- config and guard


def load_config(root: Path) -> dict:
    try:
        cfg = json.loads((root / CONFIG_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise CheckError(f"cannot read {CONFIG_FILE}: {exc}") from None
    for key in ("orgAlias", "orgId", "allowedOrgTypes", "agentMetadataTypes"):
        if key not in cfg:
            raise CheckError(f"{CONFIG_FILE} has no '{key}'")
    return cfg


def load_guard(hook: Path = HOOK):
    spec = importlib.util.spec_from_file_location("guard_sf", hook)
    if spec is None or spec.loader is None:
        raise CheckError(f"cannot load the guard hook at {hook}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _quote(arg: str) -> str:
    return f'"{arg}"' if any(c in arg for c in " '") else arg


def guarded(argv: list[str], root: Path) -> None:
    """Every command this script runs must pass the same hook Claude Code uses."""
    guard = load_guard(root / ".claude" / "hooks" / "guard_sf.py")
    previous = os.environ.get("CLAUDE_PROJECT_DIR")
    os.environ["CLAUDE_PROJECT_DIR"] = str(root)
    try:
        guard.check_shell(" ".join(_quote(a) for a in argv))
    except guard.Blocked as exc:
        raise CheckError(f"guard blocked the command: {exc}") from None
    finally:
        if previous is None:
            os.environ.pop("CLAUDE_PROJECT_DIR", None)
        else:
            os.environ["CLAUDE_PROJECT_DIR"] = previous


# --------------------------------------------------------------------- commands


def org_query_command(alias: str) -> list[str]:
    return ["sf", "data", "query", "--query", ORG_QUERY, "--target-org", alias, "--json"]


def metadata_types_command(alias: str) -> list[str]:
    return ["sf", "org", "list", "metadata-types", "--target-org", alias, "--json"]


def parse_json(text: str, what: str) -> dict:
    start = text.find("{")
    if start < 0:
        raise CheckError(f"{what}: no JSON in the output")
    try:
        return json.loads(text[start:])
    except ValueError as exc:
        raise CheckError(f"{what}: output is not valid JSON ({exc})") from None


def run_sf(argv: list[str], root: Path) -> dict:
    guarded(argv, root)
    exe = shutil.which("sf")
    if not exe:
        raise CheckError("the Salesforce CLI (sf) is not on PATH")
    proc = subprocess.run([exe, *argv[1:]], cwd=root, capture_output=True, text=True,
                          timeout=TIMEOUT_SECONDS, encoding="utf-8", errors="replace")
    envelope = parse_json(proc.stdout, " ".join(argv[:4]))
    if envelope.get("status") not in (0, None):
        message = envelope.get("message") or envelope.get("name") or "unknown error"
        raise CheckError(f"{' '.join(argv[:4])} failed: {message}")
    return envelope


# --------------------------------------------------------------------- evaluation


def same_org_id(a: str, b: str) -> bool:
    """Salesforce Ids compare on their first 15 characters (case-sensitive)."""
    return bool(a) and bool(b) and a[:15] == b[:15]


def evaluate_org(cfg: dict, envelope: dict) -> tuple[int, list[str], dict]:
    records = (envelope.get("result") or {}).get("records") or []
    if len(records) != 1:
        return INCONCLUSIVE, [f"expected 1 Organization record, got {len(records)}"], {}
    rec = records[0]
    org = {
        "id": rec.get("Id"),
        "type": rec.get("OrganizationType"),
        "isSandbox": rec.get("IsSandbox"),
        "instance": rec.get("InstanceName"),
    }
    notes = []
    if not same_org_id(org["id"] or "", cfg["orgId"]):
        return FAIL, [f"alias {cfg['orgAlias']} points to org {org['id']}, not {cfg['orgId']}"], org
    if org["isSandbox"] is True and cfg.get("allowSandbox", False):
        notes.append("org is a sandbox")
        return PASS, notes, org
    if org["type"] in cfg["allowedOrgTypes"]:
        notes.append(f"org type is {org['type']}")
        return PASS, notes, org
    return FAIL, [f"org type '{org['type']}' is not allowed: treat it as production and stop"], org


def evaluate_types(cfg: dict, envelope: dict) -> tuple[int, list[str], list[str]]:
    objects = (envelope.get("result") or {}).get("metadataObjects") or []
    available = set()
    for o in objects:
        if not isinstance(o, dict):
            continue
        available.add(o.get("xmlName"))
        # Some types are children of another type (BotVersion lives inside Bot): the
        # describe lists them only under the parent's childXmlNames.
        available.update(o.get("childXmlNames") or [])
    missing = [t for t in cfg["agentMetadataTypes"] if t not in available]
    if missing:
        return INCONCLUSIVE, [f"Agentforce metadata types missing: {', '.join(missing)}"], missing
    return PASS, [f"all {len(cfg['agentMetadataTypes'])} Agentforce metadata types are available"], []


def combine(*codes: int) -> int:
    if FAIL in codes:
        return FAIL
    if INCONCLUSIVE in codes:
        return INCONCLUSIVE
    return PASS


# --------------------------------------------------------------------- main


def check(root: Path = ROOT, runner=run_sf) -> dict:
    cfg = load_config(root)
    alias = cfg["orgAlias"]
    report: dict = {
        "checkedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "alias": alias,
        "expectedOrgId": cfg["orgId"],
        "notes": [],
    }

    try:
        org_code, org_notes, org = evaluate_org(cfg, runner(org_query_command(alias), root))
    except CheckError as exc:
        org_code, org_notes, org = INCONCLUSIVE, [str(exc)], {}
    report["org"] = org
    report["notes"] += org_notes

    if org_code == FAIL:
        report["verdict"] = VERDICTS[FAIL]
        return report

    try:
        types_code, types_notes, missing = evaluate_types(cfg, runner(metadata_types_command(alias), root))
    except CheckError as exc:
        types_code, types_notes, missing = INCONCLUSIVE, [str(exc)], []
    report["missingTypes"] = missing
    report["notes"] += types_notes
    report["verdict"] = VERDICTS[combine(org_code, types_code)]
    return report


def write_report(report: dict, root: Path = ROOT) -> Path:
    out = root / "runs" / "org-check.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return out


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    try:
        report = check()
    except CheckError as exc:
        print(f"[check_org] INCONCLUSIVE: {exc}", file=sys.stderr)
        return INCONCLUSIVE
    path = write_report(report)
    print(f"[check_org] {report['verdict']}")
    for note in report["notes"]:
        print(f"  - {note}")
    print(f"  report: {path.relative_to(ROOT).as_posix()}")
    if report["verdict"] == "PASS":
        print("  next: confirm in Setup that Einstein and Agentforce are turned on (docs/setup.md).")
    return {v: k for k, v in VERDICTS.items()}[report["verdict"]]


if __name__ == "__main__":
    sys.exit(main())
