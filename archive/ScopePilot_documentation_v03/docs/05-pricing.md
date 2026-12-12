# Estimation and commercial rules

## Estimation
Use work breakdown and reference ranges. Compare build-from-scratch, third-party integration and reuse options. Include adaptation, testing, security, integration and delivery management. Use historical actuals where available and document uncertainty. Illustrative authentication estimates: custom 40h, Clerk 12h, internal template 4h. These are examples, not validated benchmarks.

## Internal calculation
Direct cost = sum(assigned hours × effective loaded hourly cost). Total cost = direct cost + non-duplicated overhead + third-party costs + applicable contingency. Loaded rates may include salary, employer contributions and holiday pay; define policy to avoid double counting. Track base and risk scenarios separately.

## Customer calculation
Support fixed-price, time-and-materials and milestone pricing. Fixed-price pricing can reflect delivered value, market price, reference effort and reusable IP, not only actual internal effort. Time-and-materials must reflect contractually agreed billable work; never misrepresent hours. Customer prices and discounts require owner approval. Define VAT treatment explicitly.

Contribution = net revenue excluding VAT minus relevant costs. Margin = contribution / net revenue (undefined for zero revenue). Markup = contribution / cost (undefined for zero cost). Distinguish direct contribution from fully loaded profitability.

Example (fictional): 4h × NOK 500 = NOK 2,000 direct cost. Fixed customer price NOK 12,000 excluding VAT. Direct contribution NOK 10,000 (83.3%) before other costs. Customer sees agreed deliverable and price only. No internal rates, margins or private efficiency data.

## Controls
Use decimal arithmetic, effective-dated rates, currency validation, explicit rounding and immutable calculation snapshots. Reject missing rates and inconsistent totals. Never allow the proposal model to independently calculate or alter approved prices.
