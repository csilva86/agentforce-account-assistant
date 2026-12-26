"""The M0 gate: check_org.py passes only for the configured, non-production org
that exposes the Agentforce metadata types. The CLI is replaced by a fake
runner; the real commands still go through the guard hook."""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))

import check_org  # noqa: E402

ORG_ID = "00Daj0000153hxuEAA"
TYPES = ["Bot", "BotVersion", "GenAiPlannerBundle", "GenAiPlugin", "GenAiFunction",
         "GenAiPromptTemplate", "AiEvaluationDefinition"]


@pytest.fixture()
def root(tmp_path: Path) -> Path:
    cfg = json.loads((REPO / "project.config.json").read_text(encoding="utf-8"))
    (tmp_path / "project.config.json").write_text(json.dumps(cfg), encoding="utf-8")
    hooks = tmp_path / ".claude" / "hooks"
    hooks.mkdir(parents=True)
    shutil.copy(REPO / ".claude" / "hooks" / "guard_sf.py", hooks / "guard_sf.py")
    return tmp_path


def org_envelope(org_id=ORG_ID, org_type="Developer Edition", sandbox=False) -> dict:
    return {"status": 0, "result": {"records": [
        {"Id": org_id, "OrganizationType": org_type, "IsSandbox": sandbox, "InstanceName": "NA1"}]}}


def types_envelope(types=TYPES) -> dict:
    return {"status": 0, "result": {"metadataObjects": [{"xmlName": t} for t in types]}}


def fake_runner(org: dict, types: dict | Exception):
    def runner(argv, root):
        check_org.guarded(argv, root)  # the real guard still checks the command
        if argv[1:3] == ["data", "query"]:
            return org
        if isinstance(types, Exception):
            raise types
        return types
    return runner


def test_pass_developer_edition(root: Path) -> None:
    report = check_org.check(root, fake_runner(org_envelope(), types_envelope()))
    assert report["verdict"] == "PASS"
    assert report["missingTypes"] == []


def test_pass_sandbox(root: Path) -> None:
    report = check_org.check(root, fake_runner(org_envelope(org_type="Enterprise Edition", sandbox=True),
                                               types_envelope()))
    assert report["verdict"] == "PASS"


def test_fail_production(root: Path) -> None:
    report = check_org.check(root, fake_runner(org_envelope(org_type="Enterprise Edition"), types_envelope()))
    assert report["verdict"] == "FAIL"
    assert "production" in " ".join(report["notes"])
    assert "missingTypes" not in report  # stops before asking for metadata types


def test_fail_wrong_org(root: Path) -> None:
    report = check_org.check(root, fake_runner(org_envelope(org_id="00D000000000001AAA"), types_envelope()))
    assert report["verdict"] == "FAIL"


def test_fifteen_char_id_matches(root: Path) -> None:
    report = check_org.check(root, fake_runner(org_envelope(org_id=ORG_ID[:15]), types_envelope()))
    assert report["verdict"] == "PASS"


def test_inconclusive_missing_types(root: Path) -> None:
    report = check_org.check(root, fake_runner(org_envelope(), types_envelope(TYPES[:3])))
    assert report["verdict"] == "INCONCLUSIVE"
    assert "GenAiFunction" in report["missingTypes"]


def test_child_types_count_as_available(root: Path) -> None:
    """The real describe lists BotVersion only as a child of Bot."""
    envelope = {"status": 0, "result": {"metadataObjects": [
        {"xmlName": "Bot", "childXmlNames": ["BotVersion"]},
        *({"xmlName": t} for t in TYPES if t not in ("Bot", "BotVersion")),
    ]}}
    report = check_org.check(root, fake_runner(org_envelope(), envelope))
    assert report["verdict"] == "PASS"


def test_inconclusive_cli_error(root: Path) -> None:
    report = check_org.check(root, fake_runner(org_envelope(), check_org.CheckError("boom")))
    assert report["verdict"] == "INCONCLUSIVE"


def test_commands_pass_the_guard(root: Path) -> None:
    for argv in (check_org.org_query_command("agentforce-dev"), check_org.metadata_types_command("agentforce-dev")):
        check_org.guarded(argv, root)


def test_wrong_alias_is_blocked_by_guard(root: Path) -> None:
    with pytest.raises(check_org.CheckError, match="G1"):
        check_org.guarded(check_org.org_query_command("pipeline-dev"), root)


def test_report_goes_to_ignored_runs_folder(root: Path) -> None:
    path = check_org.write_report({"verdict": "PASS"}, root)
    assert path.parent.name == "runs"
    assert "runs/" in (REPO / ".gitignore").read_text(encoding="utf-8").splitlines()
