"""M5: the agent test spec and the summary script.

The agent tests run on Carlos's machine, as his admin user; no workflow logs in
to the org, and a test keeps it that way."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
SPEC = ROOT / "specs" / "Account_Assistant-testSpec.yaml"
WORKFLOWS = ROOT / ".github" / "workflows"
AGENT = ROOT / "force-app" / "main" / "default" / "aiAuthoringBundles" / "Account_Assistant" / "Account_Assistant.agent"
sys.path.insert(0, str(ROOT / "scripts"))

import agent_test_summary as summary  # noqa: E402


# --------------------------------------------------------------------- spec


@pytest.fixture(scope="module")
def spec() -> dict:
    return yaml.safe_load(SPEC.read_text(encoding="utf-8"))


def test_spec_targets_the_agent(spec: dict) -> None:
    assert spec["subjectType"] == "AGENT"
    assert spec["subjectName"] == "Account_Assistant"
    assert spec["name"] == "Account_Assistant_Tests"


def test_spec_has_the_ten_preview_scenarios(spec: dict) -> None:
    assert len(spec["testCases"]) == 10
    for case in spec["testCases"]:
        assert case["utterance"].strip()
        assert case["expectedOutcome"].strip()
        assert isinstance(case["expectedActions"], list)


def test_spec_names_only_subagents_and_actions_of_the_agent(spec: dict) -> None:
    agent = AGENT.read_text(encoding="utf-8")
    subagents = set(re.findall(r"^subagent (\w+):", agent, re.M))
    actions = set(re.findall(r"^            (\w+): @actions\.", agent, re.M))
    for case in spec["testCases"]:
        assert case["expectedTopic"] in subagents, case["utterance"]
        assert set(case["expectedActions"]) <= actions, case["utterance"]
        for turn in case.get("conversationHistory") or []:
            if turn["role"] == "agent":
                assert turn["topic"] in subagents


def test_spec_uses_only_demo_accounts(spec: dict) -> None:
    text = SPEC.read_text(encoding="utf-8")
    for name in re.findall(r"Demo [A-Z0-9][\w%]*(?: [\w%]+)*", text):
        assert name.startswith("Demo ")


def test_no_case_writes_data(spec: dict) -> None:
    """A run of the suite creates nothing: no case expects the follow-up action."""
    assert all("Create_Follow_up_Task" not in c["expectedActions"] for c in spec["testCases"])


def test_saying_no_runs_no_action(spec: dict) -> None:
    no = [c for c in spec["testCases"] if c["utterance"].strip().lower() == "não"]
    assert len(no) == 1 and no[0]["expectedActions"] == []


# --------------------------------------------------------------------- workflows


def test_no_workflow_logs_in_to_an_org() -> None:
    for wf in sorted(WORKFLOWS.glob("*.y*ml")):
        text = wf.read_text(encoding="utf-8")
        assert "org login" not in text and "sfdx" not in text.lower(), wf.name
        assert "secrets." not in text.replace("secrets.GITHUB_TOKEN", ""), wf.name


# --------------------------------------------------------------------- summary


def envelope(cases: list[dict], status: str = "COMPLETED") -> str:
    return json.dumps({"status": 0, "result": {"status": status, "testCases": cases}})


def case(utterance: str, *results: str) -> dict:
    return {"inputs": {"utterance": utterance},
            "testResults": [{"name": f"check{i}", "result": r, "expectedValue": "x", "actualValue": "y"}
                            for i, r in enumerate(results)]}


def run(tmp_path: Path, text: str) -> int:
    path = tmp_path / "run.json"
    path.write_text(text, encoding="utf-8")
    return summary.main(["agent_test_summary.py", str(path)])


def test_all_pass(tmp_path: Path, capsys) -> None:
    assert run(tmp_path, envelope([case("Busque a conta Acme", "PASS", "PASS")])) == 0
    assert "1 of 1 test cases passed" in capsys.readouterr().out


def test_one_failed_check_fails_the_run(tmp_path: Path, capsys) -> None:
    code = run(tmp_path, envelope([case("a", "PASS"), case("b", "PASS", "FAILURE")]))
    out = capsys.readouterr().out
    assert code == 1
    assert "| 2 | b | FAIL |" in out


def test_incomplete_run_fails(tmp_path: Path) -> None:
    assert run(tmp_path, envelope([case("a", "PASS")], status="ERROR")) == 1


def test_case_without_assertions_fails(tmp_path: Path) -> None:
    assert run(tmp_path, envelope([{"inputs": {"utterance": "a"}, "testResults": []}])) == 1


def test_no_cases_fails(tmp_path: Path) -> None:
    assert run(tmp_path, envelope([])) == 1


@pytest.mark.parametrize("text", ["", "not json", json.dumps({"status": 1, "message": "Auth error"})])
def test_not_a_result(tmp_path: Path, text: str) -> None:
    assert run(tmp_path, text) == 2


def test_cli_warning_before_json_is_ignored(tmp_path: Path) -> None:
    text = "Warning: @salesforce/cli update available\n" + envelope([case("a", "PASS")])
    assert run(tmp_path, text) == 0


def test_pipes_in_utterance_do_not_break_the_table(tmp_path: Path, capsys) -> None:
    run(tmp_path, envelope([case("a | b", "PASS")]))
    assert "a \\| b" in capsys.readouterr().out


def test_job_summary_is_written(tmp_path: Path, monkeypatch) -> None:
    target = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(target))
    run(tmp_path, envelope([case("a", "PASS")]))
    assert "Agent tests: Account_Assistant" in target.read_text(encoding="utf-8")


@pytest.mark.parametrize("encoding", ["utf-16", "utf-8-sig", "utf-8"])
def test_reads_powershell_and_utf8_files(tmp_path: Path, encoding: str, capsys) -> None:
    path = tmp_path / "run.json"
    path.write_bytes(envelope([case("Por que a Demo Biblioteca Central é Cold?", "PASS")]).encode(encoding))
    assert summary.main(["agent_test_summary.py", str(path)]) == 0
    assert "é Cold" in capsys.readouterr().out
