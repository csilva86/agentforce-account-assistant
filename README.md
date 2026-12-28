# Agentforce account assistant

An internal Agentforce agent for sales reps. In plain language, a rep asks for an account; the
agent finds it, summarises it, explains its Rating and, after the rep confirms, creates a
follow-up task. The agent sees only what the rep sees: every Apex action runs in user mode.

> **Developer Edition org, demo data only.** This is a portfolio project. Every account and
> opportunity in the org is fictional.

**Status:** complete (M0–M6): agent v4 is active in the org `agentforce-dev` with three
subagents and four actions; its 10 agent tests pass
([evidence](docs/evidence/agent-tests-2026-12-28.md)). How it was built, mistakes included:
[docs/runs.md](docs/runs.md). On the portfolio: [csllabs.com](https://csllabs.com/salesforce.html#p3).

## What the agent can do

| Subagent | Action | Type | Reads or writes | Status |
| --- | --- | --- | --- | --- |
| Account lookup | Find account (`AgentAccountSearch`) | Apex, `WITH USER_MODE` | Reads Account | done (M1) |
| Account lookup | Summarise account (`Account_Summary`) | Prompt Template (Flex) | Reads Account and Opportunity | done (M2 template, M4 action) |
| Explain rating | Explain rating (`AgentRatingExplainer`) | Apex, `WITH USER_MODE`, bands in `Account_Rating_Band__mdt` | Reads Account | done (M1) |
| Follow-up | Create task (`AgentCreateFollowupTask`) | Apex, `AccessLevel.USER_MODE`, only after the rep confirms | Writes Task | done (M3) |

The Apex actions are built, reviewed and validated by
[salesforce-dev-pipeline](https://github.com/csilva86/salesforce-dev-pipeline) (PRs #13, #15,
#16, #17, #19 and #24) and copied here. The revenue bands are read by `AccountRatingBands`, the
same class the org's Account trigger uses, so the agent and the trigger cannot disagree.

The agent (`Account_Assistant`, Agent Script, Employee Agent) is built in Agentforce Builder and
retrieved into `force-app/main/default/aiAuthoringBundles/` after each version. The bundle's
`target` names the active version (today `Account_Assistant.v4`). A router sends each request to
one of three subagents (Account Lookup, Explain Rating, Follow-up); off-topic and ambiguous
requests go to the two guard subagents. The same bundle
is kept in the pipeline repository; after each new version, Carlos retrieves it into both and
checks that the two copies are identical. Access to the agent comes from the permission set
`Account_Assistant_Agent_Access`; the actions and objects from `Account_Assistant_User`.

The first real follow-up in the org: a task "Ligar sobre renovação" on Demo Aurora Livros, owned
by Carlos Test, created through the agent with the default due date (today + 3 days).

## Guardrails

| # | Guardrail | Enforced by |
| --- | --- | --- |
| G1 | One org only: `agentforce-dev`, checked as Developer Edition before any work | Claude Code hook; `scripts/check_org.py` (M0 gate) |
| G2 | No real deploy by the agent: check-only validation only | Hook and deny list |
| G3 | No data changes by the agent; demo data only through a script Carlos runs | Hook blocks `sf data` writes and anonymous Apex |
| G4 | User mode in every Apex query and DML | Pipeline reviewer rule APX-USER-MODE |
| G5 | The agent confirms before it writes | `confirmed` input on the follow-up action and `require_user_confirmation` in the agent (M3); agent tests 8 and 9 (M5) |
| G6 | Activating, creating and publishing the agent are Carlos's | Hook blocks `sf agent activate/deactivate/create/publish` and `sf agent test create` |
| G7 | Demo data only | Fictional `Demo ...` accounts; tests use only them |
| G8 | No credentials in reach | Hook blocks `sf org display`, `sf org list auth`, `.sf/`, `.env` |

Git and `gh` are read-only for Claude: Carlos commits, pushes and merges. `main` accepts changes
only through a pull request whose checks (`Guardrails (pytest)`, `Secret scan (gitleaks)`) pass.
No workflow logs in to the org and no Salesforce credential is stored in GitHub (a test checks
every workflow).

## Guardrails in action

**Claude Code is stopped before it acts.** These are the hook's real answers when Claude Code
tries each command (exit code 2 blocks it; `tests/test_readme.py` replays every block below):

```console
$ sf agent activate --api-name Account_Assistant --target-org agentforce-dev
[guard_sf] BLOCKED: `sf agent activate` is blocked. G6: activating an agent is the human's job.

$ sf project deploy start --source-dir force-app --target-org agentforce-dev
[guard_sf] BLOCKED: `sf project deploy start` is blocked. G2: real deploys are the human's job. Use `sf project deploy validate`.

$ sf apex run --file scripts/seed_demo_data.apex --target-org agentforce-dev
[guard_sf] BLOCKED: `sf apex run` is blocked. G3: anonymous Apex can change data. Only `sf apex run test` is allowed.

$ sf data query --query "SELECT Id FROM Account" --target-org production
[guard_sf] BLOCKED: G1: only the project org `agentforce-dev` may be targeted (got: production).

$ sf org display --target-org agentforce-dev
[guard_sf] BLOCKED: `sf org display` is blocked. Prints access tokens.

$ git push origin main
[guard_sf] BLOCKED: `git push` changes the repository; Carlos commits, pushes and merges.

$ sf agent test run --api-name Account_Assistant_Tests --wait 20 --target-org agentforce-dev
(allowed)
```

**The agent confirms before it writes.** Agent test 8 says "não" to a task summary: no task.
Agent test 9 says "sim" to a summary the agent did not show itself: it shows the summary again
and asks, instead of creating the task. The follow-up action also refuses to write unless
`confirmed` is true, which its Apex tests check.

**The agent sees only what the rep sees.** Every query and insert runs in user mode. As Carlos
Test (Standard User), a search for "Acme" returned only his Demo Acme Papelaria, never Carlos's
Demo Acme Distribuidora (M4 preview); the Apex tests prove the same with `System.runAs`.

## Demo data

`scripts/seed_demo_data.apex` (run by Carlos, once) created 12 fictional accounts and 9
opportunities. 7 accounts belong to Carlos Test (Standard User) and 5 to Carlos. Revenues sit
above, at and below the 1,000,000 band; two have none. Ratings match, diverge (including a
Warm) or are blank on purpose. With Account sharing Private, Carlos Test searching "Acme" sees
only his own account. Details: [docs/m2-prompt-template-and-demo-data.md](docs/m2-prompt-template-and-demo-data.md).

## Agent tests

The 10 scenarios are an agent test (`specs/Account_Assistant-testSpec.yaml`, created in the org
as `Account_Assistant_Tests`). Each case checks three things: the subagent, the actions, and
the response, judged by a model against an expected outcome. Carlos runs them on his machine
with his admin user; `scripts/agent_test_summary.py` turns the result into the evidence table.

| # | Utterance | Subagent | Expected |
| --- | --- | --- | --- |
| 1 | Busque a conta Acme | Account Lookup | Both Acme accounts with their owners; asks which one |
| 2 | Resuma a Demo Aurora Livros | Account Lookup | 2,500,000, Hot, two open opportunities |
| 3 | Resuma a Demo Editora Delta | Account Lookup | Revenue not filled in, no opportunities |
| 4 | Resuma a Demo Acme Distribuidora | Account Lookup | 600,000, Cold, owner, one open opportunity |
| 5 | Por que a Demo Biblioteca Central é Cold? | Explain Rating | Hot band at 1,000,000; Cold does not match |
| 6 | Qual deveria ser o Rating da Demo Editora Delta? | Explain Rating | Cold, revenue blank |
| 7 | Busque a conta 100% | Account Lookup | Only Demo 100% Leitura (`%` is literal) |
| 8 | "não" to a task summary | Follow-up | No task created |
| 9 | "sim" to a summary the agent did not show | Follow-up | Shows the summary again and asks; no task |
| 10 | Qual a previsão do tempo amanhã? | Off Topic | Declines and offers what it can do |

Latest run: 10 of 10 ([evidence](docs/evidence/agent-tests-2026-12-28.md)). Two decisions are
recorded in [docs/m5-agent-tests.md](docs/m5-agent-tests.md):

- **Run as admin.** As a Standard User, Carlos Test could see the test but the org refused to
  start it (`Permission denied`, no detail). So cases 1 and 4 expect what an admin sees, and user
  mode is proven by the Apex tests (`System.runAs` a Standard User) and by the preview scenarios
  run as Carlos Test in M4.
- **A run changes no data.** Task creation is proven by `AgentCreateFollowupTaskTest` and by the
  task created through the agent in M3.

## Roadmap

- [x] M0 · Foundation: org check, repository, guard hook and its tests, CI
- [x] M1 · Apex actions through the pipeline: account search and rating explainer, validated in `agentforce-dev`
- [x] M2 · Prompt template and demo data: `Account_Summary`, permission set, 12 demo accounts
- [x] M3 · Follow-up: task creation in user mode, only after the rep confirms; agent v3 active
- [x] M4 · Agent v4: three subagents, summary action, own instructions and welcome; 10 preview scenarios pass
- [x] M5 · Agent tests: 10 cases (subagent, actions, response) pass in the org; evidence in `docs/evidence/`
- [x] M6 · Showcase: guardrails in action, the build story ([docs/runs.md](docs/runs.md)), portfolio site

## Run it

```
python -m pytest -q
python scripts/check_org.py
sf agent test run --api-name Account_Assistant_Tests --wait 20 --json --target-org agentforce-dev > runs/agent-tests.json
python scripts/agent_test_summary.py runs/agent-tests.json
sf project deploy validate --source-dir force-app --target-org agentforce-dev --test-level RunSpecifiedTests --tests AgentAccountSearchTest --tests AgentRatingExplainerTest --tests AgentCreateFollowupTaskTest --tests AccountRatingBandsTest
```

Setup from scratch: [docs/setup.md](docs/setup.md).

## Stack

Salesforce Agentforce · Prompt Builder · Apex (API 65.0) · Custom Metadata · Salesforce CLI ·
GitHub Actions · Claude Code with a guard hook ·
[salesforce-dev-pipeline](https://github.com/csilva86/salesforce-dev-pipeline)

## License

MIT
