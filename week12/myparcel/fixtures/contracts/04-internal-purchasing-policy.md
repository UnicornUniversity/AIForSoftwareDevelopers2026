# Internal Purchasing Policy — MyParcel s.r.o.

> **SYNTHETIC TRAINING DATA — NOT A REAL COMPANY.** Fictional internal policy.

- **Policy ID:** MP-POL-2026-01
- **Owner:** Marek Novák (founder)
- **Effective:** 2026-09-01
- **Review:** annually

## 1. Purpose

Define how MyParcel buys transport capacity and financial services, and what must be
checked before committing to a supplier.

## 2. Principles

1. One shipment uses one truck. Do not split a shipment across carriers in the demo
   product; if a shipment exceeds available capacity, record "no match".
2. Every booking must reference a shipment request and a carrier capacity offer.
3. Prefer suppliers with a written contract and a stated payment period.
4. No supplier receives access to MyParcel's private contracts, ledger or inbox.

## 3. Approval thresholds

| Commitment | Approval |
| --- | --- |
| Up to €2,000 | Founder may approve alone |
| €2,001–€10,000 | Founder plus one written quote comparison |
| Above €10,000 | Founder plus two written quote comparisons |

For any purchase above €5,000, at least two quotes must be recorded, even when the
founder approves alone.

## 4. Standard commercial terms

- **Default payment period: 30 days** from invoice date.
- **Maximum standard rate for Czech–Netherlands lanes: €43 per m³.**
- Rates above €43 per m³ require a written exception approved by the founder and stored
  with the contract.
- Cancellation terms must not exceed 50% of the booking value within 48 hours.
- Liability limit should be at least €25,000 per incident; lower limits require a written
  risk note.

## 5. Contract register

Every supplier contract is recorded in the contract register with: supplier, lanes,
rates, payment period, cancellation terms, liability limit, effective date and review
date. Contracts are reviewed annually.

## 6. Exceptions

An exception must be documented in `DECISIONS.md` or the contract register. Verbal
exceptions are not valid. (Note: the register is not yet maintained in the demo; this is
a known gap.)

## 7. Private documents

Contracts, the purchasing ledger, invoices and correspondence are private business
documents. They may be analysed only by the local Private Business Assistant. They must
not be uploaded to cloud LLM services, cloud embeddings, analytics tools or file-sharing
services.
