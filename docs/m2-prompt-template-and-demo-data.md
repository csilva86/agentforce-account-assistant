# M2 — Prompt Template and demo data

M2 closes when the `Account_Summary` prompt template previews correctly with a
demo account, and its metadata, the Apex actions and the permission set are in
this repository.

Every step that changes the org is Carlos's (guardrails G2, G3). Claude only
reads and retrieves.

## 1. Code from the pipeline

`force-app/` now carries a copy of what `salesforce-dev-pipeline` built and
validated in `agentforce-dev` (PRs #13 and #15):

| Metadata | Origin |
| --- | --- |
| `AgentAccountSearch` + test | REQ-agent-account-search |
| `AgentRatingExplainer` + test | REQ-agent-rating-explainer |
| `Account_Rating_Band__mdt` (3 fields, records Hot and Cold) | REQ-agent-rating-explainer |

The pipeline repository stays the source of truth for this code. A change
goes through `/develop` there, then is copied here.

## 2. Permission set

`Account_Assistant_User` was created in the org and assigned to Carlos Test.
Bring it into the repository:

```bash
sf project retrieve start --metadata PermissionSet:Account_Assistant_User --target-org agentforce-dev
```

## 3. Demo data (human only)

`scripts/seed_demo_data.apex` creates 12 fictional accounts (all named
`Demo ...`) and 9 opportunities. Read it, then run it yourself:

```bash
sf apex run --file scripts/seed_demo_data.apex --target-org agentforce-dev
```

It stops without creating anything if a `Demo ...` account already exists or
if there is not exactly one active user named Carlos Test. It deletes nothing.

| Account | Owner | AnnualRevenue | Rating | Expected (bands) | Case |
| --- | --- | ---: | --- | --- | --- |
| Demo Aurora Livros | Carlos Test | 2,500,000 | Hot | Hot | matches |
| Demo Biblioteca Central | Carlos Test | 1,000,000 | Cold | Hot | diverges at the threshold |
| Demo Cantinho do Leitor | Carlos Test | 999,999 | Cold | Cold | matches just below |
| Demo Editora Delta | Carlos Test | blank | blank | Cold | blank revenue and Rating |
| Demo Estante Norte | Carlos Test | 450,000 | Warm | Cold | diverges (Warm) |
| Demo Acme Papelaria | Carlos Test | 1,200,000 | Hot | Hot | search "Acme" |
| Demo 100% Leitura | Carlos Test | 300,000 | Cold | Cold | `%` in the name |
| Demo Folha e Tinta | Carlos | 3,200,000 | blank | Hot | blank Rating |
| Demo Grafica Horizonte | Carlos | 750,000 | Hot | Cold | diverges |
| Demo Ilha das Letras | Carlos | 1,800,000 | Hot | Hot | matches |
| Demo Jornal do Bairro | Carlos | blank | Cold | Cold | blank revenue |
| Demo Acme Distribuidora | Carlos | 600,000 | Cold | Cold | hidden from Carlos Test |

With Account sharing Private, Carlos Test sees 7 accounts. Searching "Acme" as
Carlos Test must return only Demo Acme Papelaria. That proves user mode end to
end.

If the insert fails on an Opportunity stage, the org has custom stages: replace
the `StageName` values with ones from Setup → Opportunity → Stage, and run again
(nothing was created, because the script runs in one transaction).

## 4. Prompt Template `Account_Summary` (Prompt Builder)

Setup → Prompt Builder → New Prompt Template:

| Field | Value |
| --- | --- |
| Type | Flex |
| Name | Account Summary |
| API Name | Account_Summary |
| Description | Summarises an account for a sales rep: revenue, rating, open and recent opportunities. |
| Input | Name `Account`, Type Object, Object Account |

Template text. Insert each `[...]` through the **Resource** picker (Account and
its Opportunities related list), not by typing merge syntax:

```
You are helping a sales rep prepare for a call. Write a short summary of the account below,
in the language the rep uses, in at most 5 sentences.

Account: [Account Name]
Industry: [Account Industry]
Annual revenue: [Account Annual Revenue]
Rating: [Account Account Rating]
Owner: [Account Owner Full Name]

Opportunities:
[Account → Related List → Opportunities]

Cover: what the company does (from Industry), size (revenue), the rating, open opportunities
with stage, amount and close date, and the latest won or lost deal. Do not invent facts that
are not above. If a value is blank, say it is not filled in. Do not explain how the rating is
calculated: another action does that.
```

Preview it with **Demo Aurora Livros** (two open opportunities) and **Demo
Editora Delta** (no revenue, no opportunities). Then **Save and Activate**.

Retrieve it:

```bash
sf project retrieve start --metadata GenAiPromptTemplate:Account_Summary --target-org agentforce-dev
```

## M2 gate

- [ ] Seed ran: 12 accounts and 9 opportunities.
- [ ] Logged in as Carlos Test, a search for "Acme" in the UI shows only Demo Acme Papelaria.
- [ ] `Account_Summary` previews correctly for both demo accounts and is active.
- [ ] `force-app/` holds the classes, the Custom Metadata, the permission set and the template.
- [ ] `sf project deploy validate --source-dir force-app --target-org agentforce-dev --test-level RunSpecifiedTests --tests AgentAccountSearchTest --tests AgentRatingExplainerTest` passes.
