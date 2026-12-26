"""The guard hook blocks everything outside the project guardrails. Each case
runs the real hook as Claude Code does: a JSON event on stdin, exit code 0
(allow) or 2 (block)."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

HOOK = Path(__file__).resolve().parents[1] / ".claude" / "hooks" / "guard_sf.py"
ALIAS = "agentforce-dev"


@pytest.fixture()
def project(tmp_path: Path) -> Path:
    (tmp_path / "project.config.json").write_text(json.dumps({"orgAlias": ALIAS}), encoding="utf-8")
    return tmp_path


def run_hook(project: Path, event: dict | str) -> subprocess.CompletedProcess:
    payload = event if isinstance(event, str) else json.dumps(event)
    env = {**os.environ, "CLAUDE_PROJECT_DIR": str(project)}
    return subprocess.run([sys.executable, str(HOOK)], input=payload.encode("utf-8"),
                          capture_output=True, env=env, timeout=30)


def bash(command: str) -> dict:
    return {"tool_name": "Bash", "tool_input": {"command": command}}


ALLOWED = [
    f'sf data query --query "SELECT Id, OrganizationType, IsSandbox FROM Organization" --target-org {ALIAS} --json',
    f"sf org list metadata-types --target-org {ALIAS} --json",
    f"sf org list metadata --metadata-type GenAiPlannerBundle --target-org {ALIAS}",
    f"sf project retrieve start --metadata Bot:Account_Assistant --target-org {ALIAS}",
    f"sf project deploy validate --source-dir force-app --target-org {ALIAS} --test-level RunLocalTests",
    f"sf apex run test --class-names AgentAccountSearchTest --code-coverage --target-org {ALIAS}",
    f"sf agent test run --api-name Account_Assistant_Tests --wait 10 --target-org {ALIAS} --json",
    f"sf agent test results --job-id 4KB000000000001 --target-org {ALIAS}",
    f"sf agent preview --api-name Account_Assistant --target-org {ALIAS}",
    "sf org list",
    "sf --version",
    "python scripts/check_org.py",
    "python -m pytest -q",
    "git status",
    "git diff --stat",
    "git log --oneline -5",
    "git branch --show-current",
    "gh pr checks 3",
    "gh run list",
]

BLOCKED = [
    (f"sf project deploy start --source-dir force-app --target-org {ALIAS}", "G2"),
    (f"sf project deploy quick --job-id 0Af000000000001 --target-org {ALIAS}", "G2"),
    (f"sf data create record --sobject Task --values \"Subject=x\" --target-org {ALIAS}", "G3"),
    (f"sf data delete record --sobject Account --record-id 001000000000001 --target-org {ALIAS}", "G3"),
    (f"sf apex run --file x.apex --target-org {ALIAS}", "G3"),
    (f"sf agent activate --api-name Account_Assistant --target-org {ALIAS}", "G6"),
    (f"sf agent deactivate --api-name Account_Assistant --target-org {ALIAS}", "G6"),
    (f"sf agent create --spec specs/agent.yaml --target-org {ALIAS}", "G6"),
    (f"sf agent test create --spec specs/tests.yaml --target-org {ALIAS}", "G6"),
    (f"sf agent publish authoring-bundle --target-org {ALIAS}", "G6"),
    ("sf data query --query \"SELECT Id FROM Account\" --target-org pipeline-dev", "G1"),
    ("sf data query --query \"SELECT Id FROM Account\"", "G1"),
    (f"sf org display --target-org {ALIAS}", "tokens"),
    ("sf org list auth", "auth"),
    ("sf org login web --alias agentforce-dev", "human"),
    ("sf alias set agentforce-dev=someone@example.com", "G1"),
    ("bash -c 'sf project deploy start'", "cannot check"),
    ("cat ~/.sf/config.json", "off limits"),
    ("git commit -m x", "Carlos"),
    ("git push origin main", "Carlos"),
    ("git branch m1-actions", "Carlos"),
    ("git checkout -b m1-actions", "Carlos"),
    ("git reset --hard HEAD~1", "Carlos"),
    ("gh pr merge 3", "read-only"),
    ("gh pr create --base main --head m1", "read-only"),
]


@pytest.mark.parametrize("command", ALLOWED)
def test_allowed(project: Path, command: str) -> None:
    result = run_hook(project, bash(command))
    assert result.returncode == 0, result.stderr.decode("utf-8")


@pytest.mark.parametrize(("command", "reason"), BLOCKED)
def test_blocked(project: Path, command: str, reason: str) -> None:
    result = run_hook(project, bash(command))
    assert result.returncode == 2
    assert reason in result.stderr.decode("utf-8")


@pytest.mark.parametrize("path", ["force-app/main/default/classes/A.cls", "specs/tests.yaml", "runs/x.json"])
def test_write_in_lane(project: Path, path: str) -> None:
    assert run_hook(project, {"tool_name": "Write", "tool_input": {"file_path": path}}).returncode == 0


@pytest.mark.parametrize("path", [".claude/settings.json", ".github/workflows/ci.yml", "project.config.json",
                                  "scripts/check_org.py", "tests/test_x.py", "README.md", ".env"])
def test_write_outside_lane(project: Path, path: str) -> None:
    assert run_hook(project, {"tool_name": "Edit", "tool_input": {"file_path": path}}).returncode == 2


def test_read_auth_files_blocked(project: Path) -> None:
    assert run_hook(project, {"tool_name": "Read", "tool_input": {"file_path": "/home/u/.sf/alias.json"}}).returncode == 2


def test_missing_config_blocks_org_commands(tmp_path: Path) -> None:
    result = run_hook(tmp_path, bash(f"sf org list metadata-types --target-org {ALIAS}"))
    assert result.returncode == 2
    assert "orgAlias" in result.stderr.decode("utf-8")


def test_accented_windows_path(tmp_path: Path) -> None:
    """Carlos keeps repositories under 'Área de Trabalho': the hook must read stdin as UTF-8."""
    root = tmp_path / "Área de Trabalho" / "repo"
    root.mkdir(parents=True)
    (root / "project.config.json").write_text(json.dumps({"orgAlias": ALIAS}), encoding="utf-8")
    target = root / "force-app" / "main" / "default" / "classes" / "Ação.cls"
    result = run_hook(root, {"tool_name": "Write", "tool_input": {"file_path": str(target)}})
    assert result.returncode == 0, result.stderr.decode("utf-8")


def test_garbage_input_fails_closed(project: Path) -> None:
    assert run_hook(project, "not json").returncode == 2


def test_salesforce_mcp_write_blocked(project: Path) -> None:
    event = {"tool_name": "mcp__salesforce__create_record", "tool_input": {}}
    assert run_hook(project, event).returncode == 2
