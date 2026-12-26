# CLAUDE.md — agentforce-account-assistant

An internal Agentforce agent for sales reps: it finds an account, explains its
Rating and creates a follow-up task. The agent is built by Carlos in
Agentforce Builder; its Apex actions come from `salesforce-dev-pipeline`; this
repository holds the retrieved metadata, the agent tests and CI.

Design doc: "CSLLABS · Agentforce — Assistente de contas".

## ⚠️ Guardrails — read before doing anything

Enforced by `.claude/hooks/guard_sf.py` (PreToolUse hook, fails closed) and the
deny list in `.claude/settings.json`. If the hook blocks a call, **do not look
for a way around it**: report the block and what you were trying to do.

| # | Rule | What it means in practice |
|---|------|---------------------------|
| **G1** | **One org only** | Every `sf` command that touches an org names `--target-org agentforce-dev` (`orgAlias` in `project.config.json`). The org must be BookManagementStrongCRM (`orgId`), and `scripts/check_org.py` must say PASS before any other work. |
| **G2** | **No real deploy** | Only `sf project deploy validate` (check-only, with tests). `deploy start/quick/resume` are Carlos's. |
| **G3** | **No data changes** | No `sf data create/update/delete/upsert/import`, no anonymous Apex, no `sf project delete`. Reads (`sf data query`) are fine. Demo data only through a script Carlos approved and runs. |
| **G4** | **User mode** | All Apex SOQL uses `WITH USER_MODE`; all DML uses `AccessLevel.USER_MODE`. |
| **G5** | **Confirm before writing** | The agent creates a Task only after the user says yes. |
| **G6** | **Activation is human** | Carlos activates, deactivates, creates and publishes the agent, and creates agent tests in the org. The hook blocks `sf agent activate/deactivate/create/publish` and `sf agent test create`. |
| **G7** | **Demo data only** | No client data in prompts, specs, tests, transcripts, commits or docs. |
| **G8** | **No credentials** | Never run `sf org display` or `sf org list auth`; never read `.sf/`, `.sfdx/`, keys or `.env`. |

Git and `gh` are read-only for Claude: Carlos creates branches, commits, pushes,
opens and merges pull requests. File tools write only `force-app/`, `specs/`
and `runs/`.

## Layout

```
.claude/hooks/guard_sf.py   guardrail hook (tests: tests/test_guard_sf.py)
.claude/settings.json       hook wiring + deny list
project.config.json         org alias, expected org Id, Agentforce metadata types
scripts/check_org.py        M0 gate: right org, not production, Agentforce types present
force-app/                  retrieved agent metadata, Apex actions, Flow, Prompt Template (API 65.0)
specs/                      agent test specs (M5)
runs/                       local reports (git-ignored)
docs/setup.md               setup and the M0 checklist
```

## Commands

```bash
python -m pytest -q             # guardrail and gate tests
python scripts/check_org.py     # M0 gate (read-only)
```

## Conventions

- Talk to Carlos in Portuguese. Code, file contents, commit messages and docs in English.
- Windows: hooks and scripts read stdin as UTF-8 bytes (the repository lives under
  "Área de Trabalho"). Keep the accented-path test.
- One milestone = one branch + one PR, merged by Carlos. `main` is protected.
