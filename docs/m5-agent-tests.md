# M5 — Agent tests

M5 closes when the 10 scenarios run as an agent test in the org and pass, and
the result is in the repository as evidence.

## Decision: run on Carlos's machine, as his admin

The agent tests run locally, with `sf agent test run` and the alias
`agentforce-dev` (Carlos's admin). No workflow logs in to the org and no
Salesforce credential is stored in GitHub; `tests/test_agent_tests.py` checks
that every workflow stays that way.

Why not Carlos Test: as a Standard User he could list the test definition
(after a permission set with ViewSetup, ViewRoles and ModifyMetadata), but the
org refused to start the run with `INTERNAL_SERVER_ERROR: Permission denied`
and no hint of the missing permission. The same test runs as the admin.

What that changes:

- Cases 1 and 4 expect what an admin sees (both Acme accounts; a summary of
  Demo Acme Distribuidora).
- That the agent sees only what a rep sees (user mode) is proven by the Apex
  tests, which run as a Standard User (`System.runAs`), and by the preview
  scenarios run as Carlos Test in M4.
- A run changes no data. Case 9 checks that a "sim" to a summary the agent did
  not show itself is not taken as a confirmation; task creation is covered by
  `AgentCreateFollowupTaskTest` and by the task created through the agent in M3.

## What is in the repository

| File | What it does |
| --- | --- |
| `specs/Account_Assistant-testSpec.yaml` | The 10 scenarios as an agent test spec |
| `force-app/.../aiEvaluationDefinitions/Account_Assistant_Tests...` | The test as it is in the org (written by `sf agent test create`) |
| `scripts/agent_test_summary.py` | Turns the JSON result into a Markdown table and exits 1 if any check failed |
| `docs/evidence/agent-tests-<date>.md` | The table of each run that counts as evidence |
| `tests/test_agent_tests.py` | Checks the spec against the agent file, the summary script, and that no workflow logs in to an org |

## Steps (Carlos)

1. Recreate the test in the org from the updated spec:

   ```powershell
   sf agent test create --spec specs/Account_Assistant-testSpec.yaml --api-name Account_Assistant_Tests --force-overwrite --target-org agentforce-dev
   ```

2. Run it and keep the result (`runs/` is not committed):

   ```powershell
   [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new()
   sf agent test run --api-name Account_Assistant_Tests --wait 20 --json --target-org agentforce-dev > runs/agent-tests.json
   python scripts/agent_test_summary.py runs/agent-tests.json
   ```

3. When it passes 10 of 10, save the table as evidence:

   ```powershell
   New-Item -ItemType Directory -Force docs/evidence | Out-Null
   python scripts/agent_test_summary.py runs/agent-tests.json > docs/evidence/agent-tests-2026-12-28.md
   ```

## M5 gate

- [ ] `Account_Assistant_Tests` in the org matches the spec (`--force-overwrite` after each spec change).
- [ ] A run passes 10 of 10; its table is in `docs/evidence/`.
- [ ] Carlos Test no longer has the test-only permission sets.
- [ ] README roadmap: M5 checked.
