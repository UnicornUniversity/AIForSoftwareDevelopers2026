# Business Context — MyParcel

> **SYNTHETIC TRAINING DATA — NOT A REAL COMPANY.** MyParcel, its founder and all
> counterparties are fictional.

## Company

- **Legal name:** MyParcel s.r.o. (fictional)
- **Founded:** 2026 (fictional)
- **Founder:** Marek Novák
- **Base:** Prague, Czechia (fictional address)
- **Headcount:** 1 founder plus part-time operations support (Jakub S.)
- **Demo date:** **2026-11-20** — all fixture times are relative to this date.

## Business model

MyParcel is a freight-capacity broker. It owns no trucks. It accepts shipment requests
from shippers and matches each shipment to spare capacity offered by independent road
carriers. The difference between the customer price and the carrier rate is MyParcel's
margin.

Rules that define the product:

1. **One shipment uses one truck.** A shipment is not split across carriers. If the
   volume exceeds available capacity, the result is "no match".
2. **Volume is measured in m³.** Weight is collected but is secondary for matching.
3. **Exact city matching in the demo.** Origin and destination cities must match the
   offer exactly; the system must not invent a nearby route.
4. **The owner assigns.** Only an authenticated owner can commit a carrier offer.
   Customers can create requests and track them; carriers do not log in.

## Geography

Initial corridors are Central European:

- Prague, Brno, Ostrava, Vienna, Kraków → Amsterdam, Rotterdam, Utrecht.
- Return loads on the same lanes matter commercially.

The Netherlands expansion campaign (change request, meeting 04) is a scope addition: the
Partner Scout researches Dutch carriers but does not change the core shipment model.

## Operational pain points

- Carrier capacity lives in spreadsheets, WhatsApp messages and email.
- The founder is often on the road and needs mobile access to pending requests.
- Contract terms, rates and payment periods are scattered across documents.
- Finding and qualifying new Dutch carriers is manual and slow.
- Private contracts and financial files must not be uploaded to cloud services.

## Stakeholders

| Role | Person (fictional) | Needs |
| --- | --- | --- |
| Founder / owner | Marek Novák | Mobile operations, fast decisions, privacy |
| Operations support | Jakub S. | Clear shipment and offer data |
| External accountant | Dita H. | Correct totals, citations, auditability |
| Shippers | Synthetic customers | Simple request form and public tracking |
| Carriers | Synthetic Dutch hauliers | No direct login in this version |

## Current process (before the system)

1. A customer emails or calls with a shipment.
2. Marek searches email and spreadsheets for capacity.
3. He negotiates and confirms by phone or email.
4. He updates a spreadsheet.
5. The customer asks for status by phone.

The system replaces steps 2–4 with a backend, portal and mobile app, while keeping all
external correspondence simulated.

## Product principles

- Calm, professional utility software; no decorative chatbot.
- Deterministic demo data; no dependence on the current date or live internet.
- Transparent matching and scoring; show the evidence and the components.
- Local-only AI for private documents; simulated-only Partner Scout.
- Honest status reporting: never claim a check, device install or deployment succeeded
  unless it actually did.
