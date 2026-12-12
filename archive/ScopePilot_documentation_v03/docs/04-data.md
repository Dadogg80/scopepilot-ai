# Proposed data model and tools

Relational model proposed; database engine not yet selected. IDs are stable; rates and catalog entries are versioned and effective-dated. All timestamps stored with timezone; capacity calculated in agreed working calendar.

| Entity | Key fields |
|---|---|
| Employee | id, display_name, role, skills, active |
| Availability | employee_id, date, capacity_hours, committed_hours, absence_hours |
| InternalRate | employee_id, effective_from, effective_to, loaded_hourly_cost, currency |
| BillingRate | role, effective_from, effective_to, hourly_rate, currency |
| EstimationCatalog | id, task_type, technology, reuse_mode, low/base/high_hours, evidence, version |
| ReusableComponent | id, name, version, stack, license, maturity, adaptation_notes |
| PricingPolicy | id, version, pricing_mode, margin_floor, risk_policy, rounding, currency |
| Project | id, customer_id, brief, target_dates, status |
| Milestone | id, project_id, title, acceptance_criteria |
| Task | id, milestone_id, skill, description, acceptance_criteria, dependency_ids |
| Estimate | task_id, version, low/base/high_hours, evidence_refs |
| Assignment | task_id, employee_id, start, end, planned_hours |
| InternalCalculation | run_id, rate_snapshot, direct_cost, overhead, contingency, total_cost, margin |
| PublicQuote | run_id, version, line_items, total, tax_treatment, terms, approval_status |
| Run / Approval | id, stage, input_version, agent_version, status, reviewer, timestamp |
| HistoricalActual | task_type, technology, actual_hours, project_ref, quality_notes |

## Tool contracts (proposed)
- `list_available_resources(skill, start, end)` returns capacity and matching IDs; no cost data.
- `get_estimation_reference(task_type, technology, reuse_mode)` returns ranges and provenance.
- `find_reusable_components(requirements, stack)` returns candidates and license constraints.
- `validate_schedule(assignments, dependencies, capacity_snapshot)` returns conflicts and feasibility.
- `calculate_internal_cost(assignments, rate_snapshot, overhead_policy)` returns reproducible totals.
- `calculate_customer_price(scope, pricing_policy, billing_rates)` returns public line items.
- `validate_public_quote(public_quote, approved_scope)` returns schema and disclosure findings.

Tools are read-only or pure calculations in MVP except controlled run persistence and owner approval. Data access is enforced server-side.
