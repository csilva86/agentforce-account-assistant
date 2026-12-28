"""The README shows the hook's real answers. Replay every `$ command` in its
console block through the hook and compare: a blocked command must print the
same line, and an `(allowed)` one must pass."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
HOOK = ROOT / ".claude" / "hooks" / "guard_sf.py"


def cases() -> list[tuple[str, str]]:
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    section = text[text.index("## Guardrails in action"):]
    block = re.search(r"```console\n(.*?)```", section, re.S).group(1)
    found = []
    lines = block.splitlines()
    for i, line in enumerate(lines):
        if line.startswith("$ "):
            found.append((line[2:], lines[i + 1]))
    return found


def test_readme_has_examples() -> None:
    assert len(cases()) >= 5


@pytest.mark.parametrize(("command", "expected"), cases())
def test_readme_block_matches_the_hook(command: str, expected: str) -> None:
    event = json.dumps({"tool_name": "Bash", "tool_input": {"command": command}})
    env = {**os.environ, "CLAUDE_PROJECT_DIR": str(ROOT)}
    result = subprocess.run([sys.executable, str(HOOK)], input=event.encode("utf-8"),
                            capture_output=True, env=env, timeout=30)
    if expected == "(allowed)":
        assert result.returncode == 0, result.stderr.decode("utf-8")
    else:
        assert result.returncode == 2
        assert result.stderr.decode("utf-8").strip() == expected
