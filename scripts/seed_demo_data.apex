// Demo data for the Agentforce account assistant (M2).
//
// HUMAN ONLY (guardrail G3): Carlos runs this himself, once, in agentforce-dev:
//   sf apex run --file scripts/seed_demo_data.apex --target-org agentforce-dev
// Claude's hook blocks this command on purpose.
//
// - 12 fictional accounts (names start with "Demo "), 7 owned by Carlos Test and
//   5 by the user running the script. All values are invented.
// - Ratings are set on purpose: some match the revenue bands, some diverge, some are blank.
// - 9 opportunities so the Account_Summary prompt template has something to summarise.
// - One insert of 12 accounts: well under the 50 accounts per transaction that the
//   org's current AccountTrigger can handle.
// - Safe to run twice: it stops if any "Demo " account already exists. It deletes nothing.

List<Account> existing = [SELECT Id FROM Account WHERE Name LIKE 'Demo %' LIMIT 1];
if (!existing.isEmpty()) {
    System.debug(LoggingLevel.ERROR, 'Demo accounts already exist. Nothing was created.');
    return;
}

List<User> testUsers = [SELECT Id FROM User WHERE Name = 'Carlos Test' AND IsActive = true LIMIT 2];
if (testUsers.size() != 1) {
    System.debug(LoggingLevel.ERROR, 'Expected exactly one active user named Carlos Test; found ' + testUsers.size() + '. Nothing was created.');
    return;
}
Id rep = testUsers[0].Id;
Id me = UserInfo.getUserId();

// Name, owner, AnnualRevenue (null = blank), Rating (null = blank). Expected Rating from the bands in brackets.
List<Account> accounts = new List<Account>{
    // Owned by Carlos Test
    new Account(Name = 'Demo Aurora Livros',        OwnerId = rep, AnnualRevenue = 2500000, Rating = 'Hot',  Industry = 'Retail'),        // [Hot]  matches
    new Account(Name = 'Demo Biblioteca Central',   OwnerId = rep, AnnualRevenue = 1000000, Rating = 'Cold', Industry = 'Education'),     // [Hot]  diverges, at the threshold
    new Account(Name = 'Demo Cantinho do Leitor',   OwnerId = rep, AnnualRevenue = 999999,  Rating = 'Cold', Industry = 'Retail'),        // [Cold] matches, just below
    new Account(Name = 'Demo Editora Delta',        OwnerId = rep, AnnualRevenue = null,    Rating = null,   Industry = 'Media'),         // [Cold] blank revenue, blank Rating
    new Account(Name = 'Demo Estante Norte',        OwnerId = rep, AnnualRevenue = 450000,  Rating = 'Warm', Industry = 'Retail'),        // [Cold] diverges (Warm)
    new Account(Name = 'Demo Acme Papelaria',       OwnerId = rep, AnnualRevenue = 1200000, Rating = 'Hot',  Industry = 'Retail'),        // [Hot]  matches; search "Acme"
    new Account(Name = 'Demo 100% Leitura',         OwnerId = rep, AnnualRevenue = 300000,  Rating = 'Cold', Industry = 'Education'),     // [Cold] matches; "%" in the name
    // Owned by the user running the script (Carlos)
    new Account(Name = 'Demo Folha e Tinta',        OwnerId = me,  AnnualRevenue = 3200000, Rating = null,   Industry = 'Manufacturing'), // [Hot]  blank Rating
    new Account(Name = 'Demo Grafica Horizonte',    OwnerId = me,  AnnualRevenue = 750000,  Rating = 'Hot',  Industry = 'Manufacturing'), // [Cold] diverges
    new Account(Name = 'Demo Ilha das Letras',      OwnerId = me,  AnnualRevenue = 1800000, Rating = 'Hot',  Industry = 'Retail'),        // [Hot]  matches
    new Account(Name = 'Demo Jornal do Bairro',     OwnerId = me,  AnnualRevenue = null,    Rating = 'Cold', Industry = 'Media'),         // [Cold] blank revenue, matches
    new Account(Name = 'Demo Acme Distribuidora',   OwnerId = me,  AnnualRevenue = 600000,  Rating = 'Cold', Industry = 'Transportation') // [Cold] matches; hidden from Carlos Test
};
insert accounts;

Map<String, Account> byName = new Map<String, Account>();
for (Account a : accounts) {
    byName.put(a.Name, a);
}

Date today = Date.today();
List<Opportunity> opportunities = new List<Opportunity>{
    new Opportunity(Name = 'Aurora - Renovacao anual',      AccountId = byName.get('Demo Aurora Livros').Id,      OwnerId = rep, StageName = 'Negotiation/Review', Amount = 180000, CloseDate = today.addDays(20)),
    new Opportunity(Name = 'Aurora - Nova filial',          AccountId = byName.get('Demo Aurora Livros').Id,      OwnerId = rep, StageName = 'Prospecting',        Amount = 95000,  CloseDate = today.addDays(75)),
    new Opportunity(Name = 'Biblioteca - Acervo digital',   AccountId = byName.get('Demo Biblioteca Central').Id, OwnerId = rep, StageName = 'Proposal/Price Quote', Amount = 120000, CloseDate = today.addDays(35)),
    new Opportunity(Name = 'Estante - Piloto',              AccountId = byName.get('Demo Estante Norte').Id,      OwnerId = rep, StageName = 'Closed Lost',        Amount = 30000,  CloseDate = today.addDays(-15)),
    new Opportunity(Name = 'Acme Papelaria - Reposicao',    AccountId = byName.get('Demo Acme Papelaria').Id,     OwnerId = rep, StageName = 'Closed Won',         Amount = 60000,  CloseDate = today.addDays(-30)),
    new Opportunity(Name = 'Folha e Tinta - Contrato 2027', AccountId = byName.get('Demo Folha e Tinta').Id,      OwnerId = me,  StageName = 'Qualification',      Amount = 250000, CloseDate = today.addDays(60)),
    new Opportunity(Name = 'Horizonte - Expansao',          AccountId = byName.get('Demo Grafica Horizonte').Id,  OwnerId = me,  StageName = 'Value Proposition',  Amount = 70000,  CloseDate = today.addDays(45)),
    new Opportunity(Name = 'Ilha - Assinaturas',            AccountId = byName.get('Demo Ilha das Letras').Id,    OwnerId = me,  StageName = 'Closed Won',         Amount = 140000, CloseDate = today.addDays(-60)),
    new Opportunity(Name = 'Acme Distribuidora - Frete',    AccountId = byName.get('Demo Acme Distribuidora').Id, OwnerId = me,  StageName = 'Id. Decision Makers', Amount = 40000,  CloseDate = today.addDays(30))
};
insert opportunities;

System.debug(LoggingLevel.ERROR, 'Created ' + accounts.size() + ' demo accounts and ' + opportunities.size() + ' opportunities.');
