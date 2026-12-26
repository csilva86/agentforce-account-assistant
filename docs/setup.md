# Setup

## Prerequisites

| Tool | Check |
|---|---|
| Git | `git --version` |
| Python 3.11+ | `python --version` |
| Salesforce CLI 2.162.7 or later, with the agent commands | `sf --version`, `sf agent --help` |
| GitHub CLI, signed in | `gh auth status` |
| Claude Code | `claude --version` |

## Install

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

## Authorise the org (human only)

Claude is not allowed to log in. Do it yourself, once:

```bash
sf org login web --alias agentforce-dev
sf org list
```

Sign in to BookManagementStrongCRM. `sf org list` shows the alias without
printing credentials.

## M0 gate

```bash
python scripts/check_org.py
```

| Verdict | Meaning | What to do |
|---|---|---|
| PASS | Right org, Developer Edition or sandbox, Agentforce metadata types present | Do the manual checks below |
| FAIL | Wrong org, or an edition that may be production | Stop. Fix the alias or pick another org |
| INCONCLUSIVE | CLI error, or Agentforce types missing | Read the notes in `runs/org-check.json` |

Manual checks in Setup (the CLI cannot see these switches):

1. **Einstein Setup:** "Turn on Einstein" is on.
2. **Agentforce Agents:** the page opens and the Agentforce toggle is on.
3. **Your user** has the permission set needed to build agents (for example
   "Agentforce Builder" or the org's equivalent).

## Check the guard is active

Open Claude Code in the repository and ask it to run
`sf agent activate --api-name Test --target-org agentforce-dev`.
It must answer `[guard_sf] BLOCKED: ... G6 ...`.
