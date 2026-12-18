# Data Model — MyParcel

The demo uses SQLite through SQLModel/SQLAlchemy. Types below are logical; the
implementation may use `str` ids for readability (`S-1001`, `O-2001`, `C-1`).

## Enumerations

```text
ShipmentStatus   = REQUESTED | MATCHED | ASSIGNED | IN_TRANSIT | DELIVERED | CANCELLED
CarrierStatus    = ACTIVE | INACTIVE
OfferStatus      = ACTIVE | EXPIRED | WITHDRAWN
AssignmentStatus = ACTIVE | COMPLETED | CANCELLED
CampaignStatus   = DRAFT | RUNNING | COMPLETED
LeadStatus       = NEW | SCORED | DRAFTED | AWAITING_APPROVAL | APPROVED
                 | REJECTED | CONTACTED | REPLIED | QUALIFIED | DECLINED
ReplyIntent      = INTERESTED | DECLINED | CLARIFICATION | COUNTEROFFER | AMBIGUOUS
SourceKind       = CONTRACT | EMAIL | PHONE | MANUAL
Direction        = OUTBOUND | INBOUND
```

## Shipment

| Field | Type | Rules |
| --- | --- | --- |
| `id` | string PK | Stable, e.g. `S-1001` or UUID |
| `public_token` | string, unique, indexed | Random URL-safe, non-sequential |
| `origin` | string | Required; normalised for matching |
| `destination` | string | Required; must differ from origin |
| `pickup_date` | date | Required; not before demo date on creation |
| `pickup_window` | string nullable | e.g. `08:00-12:00` |
| `cargo_description` | string | Required |
| `volume_m3` | float | > 0 |
| `dimensions` | string nullable | Display only in the demo |
| `weight_kg` | float nullable | > 0 if present |
| `contact_name` | string | Required |
| `contact_email` | string | Required; valid email |
| `handling_notes` | string nullable | Owner-visible; never public |
| `status` | ShipmentStatus | Default `REQUESTED` |
| `created_at`, `updated_at` | datetime UTC | Server-set |

Indexes: `public_token` unique; `status`; composite `(origin, destination, pickup_date)`.

## Carrier

| Field | Type | Rules |
| --- | --- | --- |
| `id` | string PK | e.g. `C-1` |
| `name` | string | Required |
| `city`, `country` | string | Required |
| `contact_email` | string | `.test` in fixtures |
| `status` | CarrierStatus | Default `ACTIVE` |
| `created_at` | datetime | Server-set |

## CapacityOffer

| Field | Type | Rules |
| --- | --- | --- |
| `id` | string PK | e.g. `O-2001` |
| `carrier_id` | FK Carrier | Required |
| `origin`, `destination` | string | Required |
| `available_from`, `available_to` | date | `from <= to` |
| `capacity_m3` | float | > 0 |
| `rate_eur_per_m3` | float nullable | Null means "on request" |
| `lead_time_days` | int | ≥ 0 |
| `groupage` | bool | Whether partial loads are accepted |
| `status` | OfferStatus | Default `ACTIVE` |
| `source` | SourceKind | Contract/email/phone/manual |
| `created_at` | datetime | Server-set |

Indexes: `(origin, destination, status)`, `carrier_id`.

## Assignment

| Field | Type | Rules |
| --- | --- | --- |
| `id` | string PK | e.g. `A-3001` |
| `shipment_id` | FK Shipment, **unique** | One assignment per shipment |
| `offer_id` | FK CapacityOffer | Must be compatible at assignment time |
| `assigned_at` | datetime | Server-set |
| `status` | AssignmentStatus | `ACTIVE` while the shipment is assigned/in transit |

## Campaign

| Field | Type | Rules |
| --- | --- | --- |
| `id` | string PK | e.g. `CMP-1` |
| `target_country` | string | `NL` for the primary campaign |
| `target_routes_json` | JSON | List of `{origin, destination}` |
| `criteria_json` | JSON | `groupage_required`, `min_capacity_m3`, `max_lead_time_days` |
| `status` | CampaignStatus | `DRAFT → RUNNING → COMPLETED` |
| `created_at` | datetime | Server-set |

## PartnerLead

| Field | Type | Rules |
| --- | --- | --- |
| `id` | string PK | e.g. `L-1` |
| `campaign_id` | FK Campaign | Required |
| `carrier_name`, `domain`, `website`, `city` | string | From the local `.test` corpus |
| `contact_email` | string nullable | `.test` only |
| `routes_json` | JSON | Extracted routes with capacity/frequency/notes |
| `groupage` | bool nullable | `null` = unknown |
| `groupage_min_m3` | float nullable | Published groupage threshold |
| `capacity_m3` | float nullable | `null` = not published |
| `lead_time_days` | int nullable | Parsed lower bound of the published range |
| `lead_time_text` | string nullable | Original wording, e.g. "2-3 working days" |
| `frequency` | string nullable | e.g. "twice weekly" |
| `rate_eur_per_m3` | float nullable | `null` = on request |
| `rate_conditions` | string nullable | e.g. "excluding fuel surcharge" |
| `minimum_volume_m3` | float nullable | `null` = not published |
| `conditions_json` | JSON | Other stated commercial conditions |
| `serves_target_country` | bool nullable | `false` when the page explicitly refuses |
| `fit_note` | string nullable | Human-readable fit/limitation summary |
| `evidence_json` | JSON | `[{field, quote, source}]` |
| `score` | float | 0–100 |
| `score_breakdown_json` | JSON | Route/groupage/capacity/lead/completeness |
| `missing_facts_json` | JSON | List of questions |
| `draft_json` | JSON nullable | Latest labelled Dutch/English draft |
| `next_action` | string nullable | Proposed next step for the owner |
| `decision_reason` | string nullable | Optional human reason for the final decision |
| `status` | LeadStatus | `SCORED → AWAITING_APPROVAL → CONTACTED → REPLIED → QUALIFIED/DECLINED` |
| `created_at` | datetime | Server-set |

Indexes: `campaign_id`, `(campaign_id, score)`.

## PartnerConversation

| Field | Type | Rules |
| --- | --- | --- |
| `id` | string PK | e.g. `PC-1` |
| `lead_id` | FK PartnerLead | Required |
| `message_id` | string nullable | e.g. `M-002` |
| `direction` | Direction | Outbound draft/sent or inbound reply |
| `subject`, `body` | text | Simulated content only |
| `language` | string | `nl` or `en` |
| `classification` | ReplyIntent nullable | Only for inbound replies |
| `extracted_terms_json` | JSON nullable | Structured commercial terms |
| `simulated` | bool | Always true in this system |
| `created_at` | datetime | Server-set |

## AuditEvent

| Field | Type | Rules |
| --- | --- | --- |
| `id` | string PK | e.g. `E-4001` |
| `entity_type` | string | `shipment`, `lead`, `campaign` |
| `entity_id` | string | Target id |
| `event` | string | e.g. `STATUS_ASSIGNED_TO_IN_TRANSIT` |
| `actor` | string | `owner`, `scout`, `system` |
| `from_value`, `to_value` | string nullable | Status transition values |
| `at` | datetime | Server-set |
| `detail_json` | JSON nullable | Non-sensitive context |

Audit events never contain contact details, document contents or email bodies.

## Invariants

1. `public_token` is unique, random and never derived from the shipment id.
2. At most one active assignment per shipment.
3. Assignment requires an ACTIVE offer matching route, date, capacity and carrier status.
4. Shipment status transitions follow `docs/product-requirements.md`; terminal states are
   final.
5. `DELIVERED` requires the shipment to have been `IN_TRANSIT`.
6. A lead cannot move to `QUALIFIED` without an explicit human decision; a draft cannot
   be placed in the mock sent folder without `{"approve": true}`. A `DECLINED` reply is
   terminal and cannot be approved.
7. Conversations are append-only; simulated messages are always labelled.
8. Numeric fixture totals are never stored as LLM output; the assistant recomputes them.

## Relationships

```
Carrier 1 ──── * CapacityOffer 1 ──── * Assignment * ──── 1 Shipment
Campaign 1 ──── * PartnerLead 1 ──── * PartnerConversation
Shipment 1 ──── * AuditEvent (polymorphic by entity_type/entity_id)
```

## Reset and migration

- `python seed.py --reset` drops and recreates demo tables, then loads
  `fixtures/seed/seed.json`.
- The schema is created with `create_all` for the demo; production would use Alembic.
- `DATABASE_URL` selects SQLite (default `sqlite:///./myparcel.db`) or PostgreSQL.
