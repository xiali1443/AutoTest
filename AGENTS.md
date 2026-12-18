# AutoTest collaboration guide

All development takes place in this common repository, and all vehicles and CAN data are fictional simulations. Do not attach real vehicles, ECU, physical CAN interfaces or external hardware; never permit arbitrary uploaded script execution or shell commands. Every executable script reference must map to a registered engine case.

## Ownership
| Area | Owner |
|---|---|
| frontend/, docs/frontend/ | Frontend |
| backend/, docs/backend/ | Backend |
| engine/, docs/engine/ | Engine |
| docs/contracts/, tests/, scripts/, deploy/, root README / AGENTS | Integration |

Read docs/contracts/api-v1.md and engine-v1.md first. Cross-owner changes need coordination. Use /api/v1 REST routes, snake_case fields, UTC ISO-8601 timestamps, string IDs, standard HTTP error codes. Do not depend on generated mock data for acceptance: demo records must be marked, and engine results must come from deterministic assertions. Lists use items, total, page, page_size. Do not emit secrets, personal data, or fabricated production metrics. Document actual tests and gaps; separate real implementation from planned work.
