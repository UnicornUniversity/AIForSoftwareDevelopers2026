# Open Questions — MyParcel

Unresolved items are tracked here rather than silently guessed. Each names a default used
until a decision is made.

| # | Question | Default used | Decision owner | Status |
| --- | --- | --- | --- | --- |
| Q-01 | Should matching consider nearby cities or only exact matches? | Exact city only | Product (meeting 02) | Resolved: exact |
| Q-02 | Does weight affect matching? | Recorded, not used for matching | Product | Resolved: no |
| Q-03 | Is `REQUESTED → ASSIGNED` legal without a `MATCHED` step? | Yes; assignment implies a match | Backend | Resolved: yes |
| Q-04 | Should cancelled shipments remain visible in dashboard counts? | Visible in history, excluded from pending/in-progress | Implementation | Proposed |
| Q-05 | How long is the demo owner session valid? | Static token, no expiry; clearly demo-only | Security | Proposed |
| Q-06 | Should Partner Scout campaigns persist in the main database? | Yes, separate tables | Architecture | Resolved: yes |
| Q-07 | Which Ollama model is recommended? | `llama3.1:8b` in docs; configurable | Private Assistant | Proposed; verify on local machine |
| Q-08 | Is a local web UI required for the assistant, or is CLI enough? | CLI plus a loopback UI | Private Assistant | Resolved: both, CLI is the fallback |
| Q-09 | Which AWS target? | App Runner + private ECR; optional S3/CloudFront | Infrastructure | Resolved: D-028; not deployed |
| Q-10 | How is SQLite persistence handled on AWS? | Stateless ephemeral SQLite on `/tmp`, single instance; RDS documented but not implemented | Infrastructure | Resolved: D-029; durability explicitly not claimed |
| Q-11 | Is a physical Android device available for verification? | Unknown; component docs record actual status | Mobile | Open: no device/SDK was available; LAN health from the laptop only |
| Q-12 | EAS or local Android build for the APK? | Document both; choose whatever the machine supports | Mobile | Open: neither build was run; only the JS bundle export (645 modules) |
| Q-13 | Does CI actually run remotely? | Unknown; local equivalent is the gate | CI | Open: workflow committed, YAML parsed, remote run never observed; `gh` absent |
| Q-14 | Should the web owner area be a separate app? | One Vite app with public and owner routes | Web | Resolved: one app |
| Q-15 | What is the customer-facing reference format? | `MP-<year>-<sequence>` | Backend | Resolved |
| Q-16 | Should audit events include free-text notes? | Optional, but notes must not contain PII | Backend | Proposed |
| Q-17 | Should the Scout use Ollama by default? | No; deterministic rules by default, Ollama opt-in | Partner Scout | Resolved |
| Q-18 | Are dimensions required? | Optional field, display only | Product | Resolved: optional |
| Q-19 | Is a payment reminder reply to Maas & Waal simulated? | Yes; all correspondence is simulated and labelled | Partner Scout | Resolved |
| Q-20 | How is the demo reset from a clean machine? | `scripts\setup.ps1`, `scripts\seed.ps1`, `scripts\reset-demo.ps1`; see `docs/demo-data-reset.md` | Operations | Resolved: documented and lint/test/seed/dev verified; destructive `-Yes` path awaits human approval |

## Blocking ambiguities

None. The defaults in `README.md` and `DECISIONS.md` are sufficient to proceed.
