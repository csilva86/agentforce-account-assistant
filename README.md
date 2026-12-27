# Agentforce account assistant

An internal Agentforce agent for sales reps. In plain language, a rep asks for an account; the
agent finds it, summarises it, explains its Rating and, after the rep confirms, creates a
follow-up task. The agent sees only what the rep sees: every Apex action runs in user mode.

> **Developer Edition org, demo data only.** This is a portfolio project. Every account and
> opportunity in the org is fictional.

**Status:** in progress (M0–M3 done, M4 next): agent v3 is active in the org `agentforce-dev`
with three actions; the summary template is built but not yet wired to the agent.

## What the agent can do

| Subagent | Action | Type | Reads or writes | Status |
| --- | --- | --- | --- | --- |
| Account lookup | Find account (`AgentAccountSearch`) | Apex, `WITH USER_MODE` | Reads Account | done (M1) |
| Account lookup | Summarise account (`Account_Summary`) | Prompt Template (Flex) | Reads Account and Opportunity | template done (M2); wired to the agent in M4 |
| Explain rating | Explain rating (`AgentRatingExplainer`) | Apex, `WITH USER_MODE`, bands in `Account_Rating_Band__mdt` | Reads Account | done (M1) |
| Follow-up | Create task (`AgentCreateFollowupTask`) | Apex, `AccessLevel.USER_MODE`, only after the rep confirms | Writes Task | done (M3) |

The Apex actions are built, reviewed and validated by
[salesforce-dev-pipeline](https://github.com/csilva86/salesforce-dev-pipeline) (PRs #13, #15,
#16, #17, #19 and #24) and copied here. The revenue bands are read by `AccountRatingBands`, the
same class the org's Account trigger uses, so the agent and the trigger cannot disagree.

The agent (`Account_Assistant`, Agent Script, Employee Agent) is built in Agentforce Builder and
retrieved into `force-app/main/default/aiAuthoringBundles/` after each version. The same bundle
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
| G5 | The agent confirms before it writes | `confirmed` input on the follow-up action and `require_user_confirmation` in the agent (M3); agent tests (M5) |
| G6 | Activating, creating and publishing the agent are Carlos's | Hook blocks `sf agent activate/deactivate/create/publish` and `sf agent test create` |
| G7 | Demo data only | Fictional `Demo ...` accounts; tests use only them |
| G8 | No credentials in reach | Hook blocks `sf org display`, `sf org list auth`, `.sf/`, `.env` |

Git and `gh` are read-only for Claude: Carlos commits, pushes and merges. `main` accepts changes
only through a pull request whose checks (`Guardrails (pytest)`, `Secret scan (gitleaks)`) pass.

## Demo data

`scripts/seed_demo_data.apex` (run by Carlos, once) created 12 fictional accounts and 9
opportunities. 7 accounts belong to Carlos Test (Standard User) and 5 to Carlos. Revenues sit
above, at and below the 1,000,000 band; two have none. Ratings match, diverge (including a
Warm) or are blank on purpose. With Account sharing Private, Carlos Test searching "Acme" sees
only his own account. Details: [docs/m2-prompt-template-and-demo-data.md](docs/m2-prompt-template-and-demo-data.md).

## Roadmap

- [x] M0 · Foundation: org check, repository, guard hook and its tests, CI
- [x] M1 · Apex actions through the pipeline: account search and rating explainer, validated in `agentforce-dev`
- [x] M2 · Prompt template and demo data: `Account_Summary`, permission set, 12 demo accounts
- [x] M3 · Follow-up: task creation in user mode, only after the rep confirms; agent v3 active
- [ ] M4 · Agent complete: summary action, one subagent per job, own instructions and welcome, no unused subagents
- [ ] M5 · Agent tests in CI: test spec, `sf agent test run`, GitHub Actions
- [ ] M6 · Showcase: guardrails in action, portfolio site

## Run it

```
python -m pytest -q
python scripts/check_org.py
sf project deploy validate --source-dir force-app --target-org agentforce-dev --test-level RunSpecifiedTests --tests AgentAccountSearchTest --tests AgentRatingExplainerTest --tests AgentCreateFollowupTaskTest --tests AccountRatingBandsTest
```

Setup from scratch: [docs/setup.md](docs/setup.md).

## Stack

Salesforce Agentforce · Prompt Builder · Apex (API 65.0) · Custom Metadata · Salesforce CLI ·
GitHub Actions · Claude Code with a guard hook ·
[salesforce-dev-pipeline](https://github.com/csilva86/salesforce-dev-pipeline)

## License

MIT
