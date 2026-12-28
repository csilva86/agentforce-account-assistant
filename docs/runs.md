# How it was built: milestones, what went wrong and what fixed it

This is the record of the Agentforce account assistant, milestone by milestone,
including the mistakes. Each fix went through a pull request like any other change.

| Milestone | Delivered | Pull requests |
| --- | --- | --- |
| M0 | Org check, repository, guard hook, CI | this repo #1 |
| M1 | Account search and rating explainer, built by the pipeline | pipeline #12–#15 |
| M2 | `Account_Summary` prompt template, permission set, 12 demo accounts | this repo #2, #3 |
| M3 | Follow-up action, shared rating bands, agent v3 | pipeline #16–#21, #24; this repo #4, #5 |
| M4 | Agent v4: three subagents, summary action, 10 preview scenarios | this repo #6; pipeline #26 |
| M5 | Agent tests: 10 cases, 10 of 10 | this repo #7 |
| M6 | Showcase: README, this page, portfolio site | this repo #8 |

## M0 · The org gate was wrong once

`scripts/check_org.py` checks that the alias points to the expected org, that the
org is a Developer Edition (so not production) and that the Agentforce metadata
types exist. Its first run said INCONCLUSIVE: `BotVersion` missing. The org was
fine; `BotVersion` is a child type, listed only under `Bot`. The gate now counts
child types (#1), and a test covers it.

## M1 · The pipeline needed a second alias

The Apex actions are built by
[salesforce-dev-pipeline](https://github.com/csilva86/salesforce-dev-pipeline),
whose hook allowed one org alias. Pipeline M7 added `extraOrgAliases` and a
task field `target_org`, with the same read-only and check-only commands (#12).
A test of that change assumed no confirmed task would ever carry `target_org`;
the first real one did, and #14 fixed the test. Later it turned out that
`pipeline-dev` and `agentforce-dev` are two logins to the same Developer org
(pipeline #23), so the second alias was never exercised against a second org.

## M2 · Demo data surfaced a trigger problem

The demo script inserts 12 fictional accounts in one transaction, under the 50
the org's Account trigger could handle. The log showed 12 `@future` calls: the
trigger created a "Task created in a future Method" on every new account. The
Ratings stayed as seeded, but the tasks were noise for the agent. Pipeline #18
stopped the trigger from creating them, and #19 made the trigger and the agent
read the same revenue bands.

## M3 · The bundle name looked wrong, and was not

A check-only validation listed the agent bundle as *Created*, while the org
listed `Account_Assistant_1`, `_2`, `_3`. The first idea was to rename the
folder per version. A retrieve showed the real convention: one folder without a
number, and `<target>Account_Assistant.v3</target>` in the bundle file naming
the active version (#5, pipeline #25). The idea was dropped.

## M4 · A review before activation

Version 4 split one subagent into three. A review of the Agent Script before
activation found four problems: the router had no instructions, the Follow-up
subagent had none either (its description held a note from the guide instead),
Account Lookup still described task creation and Rating, and the summary action
let the model set `isPreviewOnly`, which returns no summary. All four were fixed
in the draft, and the 10 preview scenarios passed as Carlos Test (Standard User).

## M5 · Testing as a Standard User did not work

The plan was to run the agent tests as Carlos Test from a manual GitHub workflow.
He could not see the test definition at first. A permission set with
`ViewSetup` and `ModifyMetadata` was deployed as *Unchanged*: the org dropped both
permissions without an error, because `ViewSetup` depends on `ViewRoles`, which
only a fresh deploy reported. With all three, he could see the test, but the
org refused to start it (`Permission denied`, no detail), while the same test
ran as the admin. Decision: run the agent tests locally as the admin; no
Salesforce credential goes to GitHub, and the test-only permission sets were
removed from Carlos Test. User mode stays proven by the Apex tests
(`System.runAs` a Standard User) and by the M4 preview scenarios.

The first admin run passed 6 of 10:

| Case | Problem | Fix |
| --- | --- | --- |
| 1, 4 | They expected what Carlos Test sees | Expect what an admin sees |
| 7 | "Busque 100%" went to Ambiguous Question | "Busque a conta 100%" |
| 9 | A "sim" with an injected history: the agent searched again and asked again | That is the safe behaviour (G5); the case now asserts it, so no run writes data |

A later run failed case 9 on the response check although the response was right:
the model that judges it read "Vou criar esta tarefa" as a task created. The
expected outcome now says what the response must contain. Windows PowerShell's
`>` also wrote the result in UTF-16 with broken accents; the summary script reads
UTF-16 and the guide sets the console to UTF-8 first. The next run: 10 of 10
([evidence](evidence/agent-tests-2026-12-28.md)).
