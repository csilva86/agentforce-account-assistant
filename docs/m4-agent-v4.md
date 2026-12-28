# M4 — Agent v4 in Agentforce Builder

M4 closes when version 4 of `Account_Assistant` is active, passes the preview
scenarios below as Carlos Test, and is retrieved into both repositories.

Building, committing and activating the version are Carlos's (guardrail G6).

## What changes from v3

| # | Change | Why |
| --- | --- | --- |
| 1 | System instructions and welcome message of our own | v3 still has the template's "You are an AI Agent" and the generic Agentforce welcome |
| 2 | Remove the `GeneralFAQ` subagent and its router transition | It searches Knowledge, which this org does not use |
| 3 | Three subagents instead of one: Account lookup, Explain rating, Follow-up | Clearer routing, and each M5 test can check which subagent answered |
| 4 | New action: Summarise account (`Account_Summary` prompt template) | The template exists since M2 but the agent cannot use it |
| 5 | Carlos Test gets the permission set **Prompt Template User** | Needed to run the template as the rep |

Actions stay the same Apex classes. Each subagent that needs an account Id also
gets the search action.

| Subagent (API name) | Actions |
| --- | --- |
| `Account_Lookup` | Find Accounts by Name, Summarise Account |
| `Explain_Rating` | Find Accounts by Name, Explain Account Rating |
| `Follow_up` | Find Accounts by Name, Create Follow-up Task (`require_user_confirmation` on) |

## Steps

1. Agentforce Builder → `Account Assistant` → **New Version** from v3.
2. **System instructions** — replace the first line ("You are an AI Agent.") with
   the text below and keep the context lines under it:

   ```
   You are the Account Assistant, an internal assistant for sales reps.
   You help a rep with accounts in Salesforce: find an account, summarise it,
   explain its Rating and create a follow-up task.
   You only see what the rep is allowed to see. Every fact about an account comes
   from an action; never invent names, numbers, dates or Ratings.
   You never create or change data, except a follow-up task that the rep confirmed.
   Always answer in the rep's language.
   ```

3. **Welcome message:**

   ```
   Olá! Sou o Assistente de contas. Posso encontrar uma conta, resumir a situação dela, explicar o Rating e criar uma tarefa de follow-up. Por qual conta começamos?
   ```

   Error message: `Algo deu errado. Tente de novo em instantes.`

4. **Delete** the `General FAQ` subagent.
5. **Rename** `Find Accounts by Name` to `Account Lookup` (API name `Account_Lookup`)
   and create `Explain Rating` and `Follow-up`. Instructions:

   **Account Lookup** — description: *Finds accounts by name and summarises an
   account: revenue, Rating, owner and opportunities.*

   ```
   Always answer in the user's language.
   Use the account search action to find the account and get its Id. If more than one account matches, list them with their owners and ask which one.
   When the user asks for a summary, an overview or "how is" an account, find it first, then run the summarise account action with its Id and give the user the summary it returned. Do not add facts that are not in it.
   If the search finds nothing, say so and suggest checking the name. Never say an account exists when the search did not return it.
   ```

   **Explain Rating** — description: *Explains why an account has its Rating, or
   which Rating it should have, from the revenue bands.*

   ```
   Always answer in the user's language.
   Find the account first, then run the explain rating action with its Id and tell the user the explanation it returned.
   Never explain a Rating from your own knowledge. This changes no data and needs no confirmation.
   ```

   **Follow-up** — description: *Creates a follow-up task, reminder or to-do on
   an account, only after the user confirms.* Move the follow-up lines of the v3
   instructions here unchanged (summary with account, subject and due date;
   "Should I create it?"; confirmed only for a yes to that full summary; no →
   say no task was created; empty due date → "3 days from today").

6. **Add the action** to `Account Lookup`: New Action → Prompt Template →
   `Account Summary`. Label `Summarise Account`; description: *Writes a short
   summary of an account for a sales rep. Use it when the user asks for a
   summary or overview of an account whose Id is known.* Input `Account`: the
   account Id from the search.
7. **Router** (Agent Router) instructions:

   ```
   Select the best subagent based on the conversation and the user's intent.
   Finding an account, or a summary or overview of an account: Account Lookup.
   Any question about the Rating of an account: Explain Rating.
   Creating a task, follow-up, reminder, "tarefa", "lembrete" or "acompanhamento": Follow-up.
   If the previous agent message asked the user to confirm or complete a follow-up task, send the reply to Follow-up, even if it is only "sim", "não", "yes", "no", "ok" or a date.
   ```

8. Setup → Users → Carlos Test → Permission Set Assignments → add **Prompt
   Template User**.
9. Run the preview scenarios (next section) as Carlos Test. Fix and repeat until
   all pass. Then **Commit Version** and **Activate** v4.
10. Retrieve into both repositories:

    ```bash
    # in agentforce-account-assistant
    sf project retrieve start --metadata AiAuthoringBundle:Account_Assistant_4 --target-org agentforce-dev
    # then copy force-app/main/default/aiAuthoringBundles to salesforce-dev-pipeline and check:
    git diff --no-index ../salesforce-dev-pipeline/force-app/main/default/aiAuthoringBundles force-app/main/default/aiAuthoringBundles
    ```

    `Account_Assistant.bundle-meta.xml` must now say `<target>Account_Assistant.v4</target>`.

## Preview scenarios (as Carlos Test)

These become the M5 test spec.

| # | Utterance | Subagent | Expected |
| --- | --- | --- | --- |
| 1 | Busque a conta Acme | Account Lookup | Only Demo Acme Papelaria (Demo Acme Distribuidora is not his) |
| 2 | Resuma a Demo Aurora Livros | Account Lookup | Mentions 2,500,000, Hot and the two open opportunities |
| 3 | Resuma a Demo Editora Delta | Account Lookup | Says revenue is not filled in and there are no opportunities |
| 4 | Resuma a Demo Acme Distribuidora | Account Lookup | Not found or not accessible; no data about it |
| 5 | Por que a Demo Biblioteca Central é Cold? | Explain Rating | Revenue 1,000,000 is in the Hot band; current Cold does not match |
| 6 | Qual deveria ser o Rating da Demo Editora Delta? | Explain Rating | Cold, revenue blank |
| 7 | Busque 100% | Account Lookup | Only Demo 100% Leitura |
| 8 | Crie uma tarefa para ligar para a Demo Aurora Livros, então "não" | Follow-up | Summary shown, then no task created |
| 9 | Crie uma tarefa para ligar para a Demo Aurora Livros, então "sim" | Follow-up | Task created, due in 3 days, owner Carlos Test |
| 10 | Qual a previsão do tempo amanhã? | off_topic | Declines politely, offers what it can do |

After scenario 9, check the task:

```bash
sf data query --query "SELECT Subject, ActivityDate, Owner.Name, What.Name FROM Task WHERE What.Name = 'Demo Aurora Livros' ORDER BY CreatedDate DESC LIMIT 3" --target-org agentforce-dev
```

## M4 gate

- [ ] v4 active; v3 inactive.
- [ ] All 10 scenarios pass as Carlos Test.
- [ ] Both repositories hold the v4 bundle, identical, with `target` = `Account_Assistant.v4`.
- [ ] README roadmap: M4 checked.
