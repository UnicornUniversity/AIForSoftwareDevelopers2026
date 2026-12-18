# Fictional Data Catalog

> **SYNTHETIC TRAINING DATA — NOT A REAL COMPANY.** Every company, person, address,
> domain, price, contract and message in this repository is invented.

## Inventory

| Path | Contents | Used by |
| --- | --- | --- |
| `meetings/01-initial-discovery.md` | Founder interview: idea, constraints, one-truck rule | Spec, project narrative |
| `meetings/02-requirements-clarification.md` | Form fields, statuses, matching, owner workflow | Backend, web, mobile |
| `meetings/03-technical-and-operations.md` | Architecture, privacy, financial data, Scout intent | Architecture, assistant, Scout |
| `meetings/04-change-request.md` | Netherlands expansion and Partner Scout requirements | Partner Scout |
| `fixtures/partner-websites/*/index.html` | Seven fictional Dutch carrier websites | Partner Scout corpus |
| `fixtures/partner-websites/corpus.json` | Corpus manifest | Partner Scout adapter |
| `fixtures/simulated-emails/inbox.json` | Mock mailbox: six threads, thirteen messages | Partner Scout mailbox adapter |
| `fixtures/contracts/01-*.md` | Van Dijk supplier contract | Private Assistant, evidence |
| `fixtures/contracts/02-*.md` | Maas & Waal supplier terms | Private Assistant, evidence |
| `fixtures/contracts/03-*.md` | Noordzee framework agreement | Private Assistant, evidence |
| `fixtures/contracts/04-*.md` | Internal purchasing policy | Private Assistant, evidence |
| `fixtures/financial-data/ledger.csv` | Twelve ledger rows, Sep–Oct 2026 | Private Assistant |
| `fixtures/financial-data/invoices.csv` | Seven carrier invoices | Private Assistant |
| `fixtures/financial-data/payment-notices/*` | Two notices | Private Assistant |
| `fixtures/financial-data/data-dictionary.md` | Column meanings and computation rules | Assistant, tests |
| `fixtures/seed/seed.json` | 4 carriers, 4 offers, 8 shipments, 3 assignments | Backend seed |
| `fixtures/README.md` | Warning and usage rules | Everyone |

## Carrier corpus at a glance

| Carrier | City | Expected Scout outcome |
| --- | --- | --- |
| Van Dijk Transport BV | Rotterdam | **Strong match**: routes, groupage, 120 m³, 2–3 days, €38 |
| Hollands Vrachtnetwerk | Den Haag | Strong route and speed but €52 and Den Haag pickup |
| Maas & Waal Cargo BV | Nijmegen | **Counteroffer**: min 40 m³, €45, 3–4 days |
| Noordzee Groupage BV | Utrecht | **Interested but incomplete**: capacity and rate missing |
| Brabant Bulkwagen BV | Eindhoven | **Ambiguous**: full loads only, Prague "on request" |
| Zuidwest Vracht BV | Breda | **Refusal**: does not drive to Czechia |
| Randstad Stadsdistributie | Amsterdam | **Domestic-only**: city distribution, no international |

## Deliberate inconsistencies

These are intentional. They give the project something to notice and give the assistant
something to surface rather than smooth over.

1. **Van Dijk rate:** contract says €37/m³ (Rotterdam–Prague); the website says "from
   €38"; the simulated email says €38. The seed offer uses €38.
2. **Van Dijk payment period:** contract says 30 days; the website says 14 days.
3. **Maas & Waal rate:** €45/m³ exceeds the internal policy cap of €43/m³, and no written
   exception exists.
4. **Maas & Waal payment period:** 45 days, while the internal policy default is 30 days.
5. **Ledger vs. invoices:** ledger expenses total €10,640; paid invoices total €10,760.
   The €120 difference is the fuel surcharge described in PN-001. The open €900 invoice
   INV-2026-007 is not in the ledger yet.
6. **Noordzee liability:** €10,000, below the policy's suggested €25,000 minimum, with no
   risk note.
7. **One truck vs. splitting:** meeting 01 states one truck per shipment; meeting 02 has
   Jakub mentioning splitting large loads. The policy resolves it: no splitting in the
   demo.
8. **Geography:** meeting 01 says initial routes are Central European; meeting 03
   discusses Dutch carriers; meeting 04 formally adds the expansion.
9. **Noordzee offer:** the website publishes no weekly capacity and no rate; seed offer
   O-2004 has 55 m³ and €42 because the founder entered it manually from a phone call.
10. **Brabant Bulkwagen:** the website lists "Eindhoven → Praag: op aanvraag" while the
    simulated reply is ambiguous about the week and volume; no confirmed offer exists.
11. **Hollands Vrachtnetwerk:** the website lists Rotterdam → Brno daily, but the email
    confirms Den Haag pickup and a €90 Rotterdam surcharge.
12. **ChatGPT suggestion:** in meeting 03 Dita raises using ChatGPT for convenience; the
    agreed rule forbids cloud processing of private documents. The transcript records
    the suggestion, not an approval.

## Canonical sources by component

- **Shipment model and statuses:** `docs/product-requirements.md` and
  `docs/data-model.md` (derived from meetings 01–02).
- **Matching rules:** `docs/product-requirements.md`; seed offers in
  `fixtures/seed/seed.json`.
- **Carrier evidence:** `fixtures/partner-websites/` and
  `fixtures/simulated-emails/inbox.json`.
- **Financial figures:** `fixtures/financial-data/` only. Never reuse numbers from the
  website copy as if they were booked transactions.
