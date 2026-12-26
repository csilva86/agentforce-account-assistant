# Agentforce account assistant

An internal Agentforce agent for sales reps. It finds an account, explains its
Rating and creates a follow-up task, and it only sees what the rep sees: every
Apex action runs in user mode.

| Subagent | Action | Type |
| --- | --- | --- |
| Account lookup | Find account (`AgentAccountSearch`) | Apex, `WITH USER_MODE` |
| Account lookup | Summarise account (`Account_Summary`) | Prompt Template |
| Explain rating | Explain rating (`AgentRatingExplainer`) | Apex, `WITH USER_MODE` |
| Follow-up | Create task (after the rep confirms) | Apex in user mode, called from a Flow |

The agent is built in Agentforce Builder and retrieved here after each
version. The Apex actions are built by
[salesforce-dev-pipeline](https://github.com/csilva86/salesforce-dev-pipeline).
Claude Code works in this repository behind a guard hook; see `CLAUDE.md`.

## Status

| Milestone | Scope | Status |
| --- | --- | --- |
| M0 | Org check, repository, guard hook, CI | in progress |
| M1 | Apex actions through the pipeline | planned |
| M2 | Deploy, Prompt Template, demo data | planned |
| M3 | Follow-up task | planned |
| M4 | Agent in Builder, preview, retrieve | planned |
| M5 | Agent tests in CI | planned |
| M6 | Showcase | planned |

## Quick start

See [docs/setup.md](docs/setup.md).

## License

MIT
