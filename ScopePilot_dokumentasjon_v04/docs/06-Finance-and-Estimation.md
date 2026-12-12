# Document 06 – Financial & Estimation Specification

**Project:** ScopePilot AI (proposed project name)  
**File name:** `06-Finance-and-Estimation.md`  
**Revision:** v0.4  
**Date:** 12 December 2026  
**Status:** Draft for review

## 1. Detailed development estimation

Estimation Agent shall estimate concrete development tasks, not just high-level functions.

A project shall, for example, be able to be broken down into the following tasks when they are relevant:

| Development task                        | Estimate, example |
| --------------------------------------- | ----------------- |
| Create repository and project structure | 2 hours           |
| Configure Next.js and TypeScript        | 3 hours           |
| Implement authentication                | 8 hours           |
| Create database model                   | 8 hours           |
| Implement API endpoints                 | 12 hours          |
| Develop user interface                  | 24 hours          |
| Implement agent integration             | 16 hours          |
| Testing and quality assurance           | 12 hours          |
| Deployment and configuration            | 5 hours           |
| **Total**                               | **90 hours**      |

These are synthetic example values, not approved reference estimates.

The authentication row (8 hours) is a project example with no stated implementation method, and shall not be used as a general authentication reference (approved). See chapter 10.6 for the 40/12/4-hour references.

Each task shall have estimated time, required competence, technical dependencies, uncertainty and estimate basis.

## 2. Reuse of existing components

Before the agent estimates development from scratch, it shall examine whether the project can use existing components, templates or previously developed solutions.

Technical Knowledge Agent shall maintain reference knowledge about, among other things, authentication, framework setup, databases, API integrations, CI/CD, testing and deployment.

Reuse shall still include necessary adaptation, integration and testing.

## 3. Resource-based estimates

The estimation shall take into account the employees' documented competence and availability.

The system shall not assume that all employees have the same productivity. At the same time, it shall not invent individual productivity data when such information is missing.

The estimates shall distinguish between work effort in hours and expected delivery time in calendar days.

## 4. Resource allocation

Employees shall be able to be allocated by percentage to several projects at the same time.

| Fictitious employee | Allocation |
| --- | --- |
| Project A | 50 % |
| Project B | 30 % |
| Free capacity | 20 % |

Holidays, absence, existing commitments and technical task dependencies shall be included in the delivery forecast.

Proposal drafts shall not automatically reserve employees.

## 5. Financial calculations

The standard target is 35 % gross project margin.

```text
Margin = (Sales price − Cost) / Sales price
Sales price = Cost / (1 − Target margin)
```

The business logic shall be implemented as deterministic and testable calculation functions. The language model shall not be responsible for the final mathematical calculation.

## 6. Price calculation

### Example of the financial calculator

Illustration of the planned calculation logic in the application.

Approved standard example. All amounts excl. VAT.

| Parameter | Value |
| --- | --- |
| Direct project cost | NOK 100,000 |
| Risk buffer (10 %) | NOK 10,000 |
| Calculated cost incl. buffer | NOK 110,000 |
| Target margin | 35 % |
| Customer discount | 0 % |
| Recommended sales price | NOK 169,230.77 (110,000 / 0.65) |
| Sales price after discount | NOK 169,230.77 |
| Calculated project contribution | NOK 59,230.77 |
| Calculated margin | 35.0 % |

Assumption: NOK 100,000 is the whole cost basis before buffer. Other direct or indirect costs must be included in the basis. If the buffer is not used and actual cost is NOK 100,000, realised margin becomes about 40.91 %. The 10 percent is an example buffer, not a mandatory risk buffer for all projects.

The risk buffer shall be shown separately from other costs. Calculated margin and actual realised margin shall not be mixed.

## 7. Margin alerts

Approved: 35 % and 25 % are configurable default thresholds. 25 % is not an absolute technical lower limit, because there may be strategic reasons to accept a lower margin.

| Margin | Status | Consequence |
| --- | --- | --- |
| 35 % or higher | Green: target margin achieved | Ordinary proposal approval |
| 25 % to below 35 % | Yellow: below target margin | Warning and documented justification at approval |
| Below 25 % | Red: critical margin deviation | Final approval blocked until the owner explicitly approves the deviation |

Negative margins shall be made visible as expected loss. Financial Agent proposes measures such as a higher sales price, reduced scope, reuse of components, alternative resource plans or another commercial model. The agent shall never reduce quality, change the customer's requirements or manipulate the cost basis merely to achieve a desired margin.

The user shall be able to approve a lower margin with documented justification.

The threshold values were confirmed by the owner on 12 December 2026: green from 35 %, yellow from 25 % to below 35 %, red below 25 %. Red marks the proposal for the owner's review.

## 8. Strategic discounts

In the case of a discount, the system shall preserve the original recommended price, the approved sales price, the discount amount, the margin impact and the commercial justification.

The discount shall not automatically be carried over to future project phases.

Under price pressure the agent shall also be able to propose reduced scope or alternative delivery models.

## 9. Customer proposals

Internal development tasks shall be able to be grouped into understandable work packages for the customer.

Proposal Agent shall be able to produce proposals with one total price, a high-level price breakdown or a detailed work package breakdown, depending on documented customer preferences.

Internal hourly costs, employee salary and profit calculations shall not be exposed to the customer.

The standard proposal validity is 14 days, with the possibility of individual adjustment. After expiry, price, capacity and delivery time shall be reassessed.

## 10. Calculation rules and controls (carried over from V3)

### 10.1 Internal calculation

Direct cost = sum(assigned hours × current loaded hourly cost). Total cost = direct cost + non-duplicated overhead + third-party costs + relevant contingency. Loaded rates may include salary, employer's tax and holiday pay. A policy must be defined to avoid double counting. Base and risk scenarios are tracked separately.

### 10.2 Customer price and pricing models

The pricing models are fixed price, running hours, milestone-based price and hybrid. The system distinguishes between three values (approved):

| Value | Meaning |
| --- | --- |
| Internal project cost | What the delivery is expected to cost the company |
| Target-margin-based price | Cost / (1 − 0.35). Financial reference point, not a binding sales price |
| Approved customer price | Final sales price set by the owner |

Financial Agent may in addition recommend a value-based price from customer value, documented market price, reusable technology, intellectual property rights and the delivery's complexity (BR-07). Fixed price may therefore be legitimate even if development time has been reduced through reuse. With running hours, invoiced hours shall match the agreed invoicing terms and never be misrepresented. Customer prices and discounts require the owner's approval, and the owner has the final say. VAT treatment shall be defined explicitly.

### 10.3 Definitions

- Contribution = net revenue excl. VAT minus relevant costs.
- Margin = contribution / net revenue (undefined at zero revenue).
- Markup = contribution / cost (undefined at zero cost).
- Distinguish between direct contribution and fully loaded profitability.

### 10.4 Example (fictitious, from V3)

4 hours × NOK 500 = NOK 2,000 direct cost. Fixed customer price NOK 12,000 excl. VAT. Direct contribution NOK 10,000 (83.3 %) before other costs. The customer sees only the agreed deliverable and price, no internal rates, margins or private efficiency data.

### 10.5 Controls

Use decimal arithmetic, validity period on rates, currency validation, explicit rounding and immutable calculation snapshots. Missing rates and inconsistent totals shall be rejected. The proposal model shall never itself calculate or change approved prices.

### 10.6 Estimation format and examples (carried over from V3)

Estimates are given as low/base/high hours (low ≤ base ≤ high) with evidence, confidence and justification, without unrealistic precision. Compare building from scratch, third-party integration and reuse, and include adaptation, testing, security, integration and delivery management.

Approved: keep V3's differentiated illustrative authentication references.

| Implementation option | Illustrative estimate |
| --- | --- |
| Develop own authentication solution | 40 hours |
| Integrate Clerk or a similar third-party solution | 12 hours |
| Reuse existing internal authentication template | 4 hours |

The figures represent different work scopes and are not competing estimates for the same task. They are synthetic examples, not validated production estimates. Own authentication shall not be developed in ScopePilot AI unless a specific requirement calls for it. For each reference estimate, technology, degree of reuse, task scope, source, uncertainty and low, expected and high estimates are registered.

## 11. MVP calculator (EUR, 12 December 2026)

Financial Agent never calculates itself. It calls these deterministic calculators as tools. Currency in the MVP is EUR. Earlier NOK examples in the document are illustrations, and currency is configurable.

**Rules (revised 12 December, pricing model changed by the owner):**

1. **Internal cost** comes from fixed monthly salaries, not from an hourly rate set by hand.
   - Loaded monthly cost = monthly salary × 1.14 × 1.14. This covers 12 % holiday pay and about 2 % pension (together 14 %), then about 14 % employer's tax.
   - Productive hours = about 1,690 per year (37.5 hours per week, 5 weeks of holiday and public holidays), that is about 141 per month.
   - Internal hourly cost = loaded monthly cost × 12 / 1,690, rounded to two decimals.
   - The assumptions (the percentages and 1,690 hours) are assumptions based on Norwegian conditions and are kept as configuration, not in the code.
2. **Customer price** comes from a **rate card per market**, not from cost / 0.65. Price = hours × rate card rate × (1 + buffer). The margin is the result: (price − cost) / price.
3. **Buffer** is 15 % on new work and 5 % on reuse. It is added to both cost and price.
4. **Minimum price (floor):** cost / (1 − 0.35). Used only as a check. If the price is below the floor, the margin is below 35 %.
5. **Margin status** (chapter 7, confirmed by the owner): green ≥ 35 %, yellow 25 % to below 35 %, red < 25 %. Yellow and red flag the proposal for the owner's review.
6. The owner can always approve a different price. Financial Agent never calculates itself.

**Mock salaries and internal hourly cost (EUR, synthetic):**

| Role | Monthly salary | Loaded per month | Internal hourly cost |
| --- | --- | --- | --- |
| Senior | 5,000 | 6,498.00 | 46.14 |
| Mid | 2,860 | 3,716.86 | 26.39 |
| Junior | 2,140 | 2,781.14 | 19.75 |
| Designer | 3,210 | 4,171.72 | 29.62 |
| Tester | 2,500 | 3,249.00 | 23.07 |
| Project manager | 4,290 | 5,575.28 | 39.59 |

**Rate cards per market (EUR per hour).** These are customer rates, not internal costs. The rate cards are synthetic mock data, open to adjustment, and are in `mockdata/rate-cards.json`. NO/UK is set from the owner's experience (NOK 1,500/hour as a consultant, about EUR 120 for senior), and the other roles are scaled with the same ratio (120 / 70 ≈ 1.71) and rounded. ES/IT uses the existing rate card for a lower market.

| Role | Internal hourly cost | NO/UK rate | NO/UK margin | ES/IT rate | ES/IT margin |
| --- | --- | --- | --- | --- | --- |
| Senior | 46.14 | 120 | 61.55 % | 70 | 34.09 % |
| Mid | 26.39 | 69 | 61.75 % | 40 | 34.02 % |
| Junior | 19.75 | 51 | 61.27 % | 30 | 34.17 % |
| Designer | 29.62 | 77 | 61.53 % | 45 | 34.18 % |
| Tester | 23.07 | 60 | 61.55 % | 35 | 34.09 % |
| Project manager | 39.59 | 103 | 61.56 % | 60 | 34.02 % |

The margins are per hour before buffer. Buffer on both cost and price does not change them noticeably. NO/UK ends up green (well above 35 %), ES/IT yellow (about 34 %), cf. ADR-064.

## 12. Rule set for reuse (alternative B, decided by the owner)

Reused components are priced on integration hours plus a component/IP fee. The customer shall not take the whole benefit of the owner's templates and reusable components, and the margin gives room for discounts elsewhere. This reinstates the idea in V3 BR-07 that reusable IP has value of its own (ADR-057).

**Variables (per component, from the component library)**

- `B` = original build hours. Build cost varies from component to component.
- `I` = integration hours on reuse.
- `r` = customer rate from the rate card for the role. `c` = internal hourly cost for the role.
- `p` = IP percentage (`ipFeePercent`, default 30). `bn` = 15 % (new-build buffer), `bg` = 5 % (reuse buffer).

**Rules**

1. **New-build value** = B × r (without buffer). **IP fee** = p × new-build value. The percentage is configurable per component, and it is not lowered automatically when the component has earned back its build cost.
2. **Price for reuse** = I × r × (1 + bg) + IP fee.
3. **Internal cost on reuse** = I × c × (1 + bg). The original build cost is a sunk cost and is not included.
4. **Minimum price (floor)** = internal cost / (1 − 0.35). The IP fee can never cause the price to end up below the floor.
5. **Cap:** The price for reuse shall be lower than the new-build price to the customer, B × r × (1 + bn). Otherwise reuse has no value for the customer.
6. **Margin thresholds** apply as in chapter 7 (green ≥ 35 %, yellow 25 % to below 35 %, red < 25 %), measured on the whole proposal.
7. **Discounts are taken from the IP fee first**, never from the integration hours. This keeps the price above the floor. A discount that makes the proposal's margin yellow or red is flagged for the owner's review.
8. The calculator does all calculation. Financial Agent never calculates itself, and the customer proposal shows neither IP fee, buffer nor margin.

### Example: authentication (`auth-basic`)

Only an illustration of the rules above, not part of them. The original build cost was EUR 1,200 internally (the owner's figure), that is B = 26 senior hours at EUR 46.14 (1,199.64, rounded). Reuse requires I = 4 hours. r = 70, c = 46.14, p = 30 %.

| Item | Amount (EUR) |
| --- | --- |
| 1. Our original internal build cost (sunk) | 1,200.00 |
| 2. Our internal cost on reuse (4 h × 46.14 × 1.05) | 193.79 |
| 3. Customer pays for a new build (26 h × 70 × 1.15) | 2,093.00 |
| 4. Our offered price | 840.00 |
| ... integration (4 h × 70 × 1.05) | 294.00 |
| ... IP fee (30 % × 26 h × 70) | 546.00 |
| 5. Customer's saving versus new build | 1,253.00 (59.9 %) |
| 6. Our contribution | 646.21 |
| 6. Our margin | 76.9 % |
| Minimum price (193.79 / 0.65) | 298.14 |

### Example: frontend built from scratch

Illustration of the pricing model on new work (no reuse): 5 pages and 10 UI components. Internal hourly cost from `mockdata/team.json`, customer rate from the rate card for a lower market, buffer 15 % on both cost and price.

| Role | Hours | Internal hourly cost | Cost | Customer rate | Price |
| --- | --- | --- | --- | --- | --- |
| Designer | 20 | 29.62 | 592.40 | 45 | 900.00 |
| Mid developer | 55 | 26.39 | 1,451.45 | 40 | 2,200.00 |
| Tester | 10 | 23.07 | 230.70 | 35 | 350.00 |
| Total hours | 85 | | 2,274.55 | | 3,450.00 |
| Buffer 15 % | | | 341.18 | | 517.50 |
| **Total** | | | **2,615.73** | | **3,967.50** |

Contribution EUR 1,351.77. Margin = 1,351.77 / 3,967.50 = **34.07 %**, that is **yellow** (25 % to below 35 %). The minimum price is 2,615.73 / 0.65 = EUR 4,024.20, so the price is EUR 56.70 below the floor. The margin ends up just below 35 % because the ratio between customer rate and internal hourly cost is about 1.52 for all roles. To reach 35 %, a price of at least EUR 4,024.20 is needed. Buffer on both cost and price is confirmed by the owner.

**Rate cards and yellow margin (decided by the owner):** The rate card for a lower market is kept as it is (senior EUR 70/h etc.). It gives a margin of about 34 % (yellow), and this is accepted. Yellow is a flag for the owner's review, not a block. A thinner margin in cheaper markets may be worth it to win work. More expensive markets give a higher margin, for example senior about EUR 120/h against internal cost 46.14, which is about 61.6 % (green). Rate cards for NO/UK and ES/IT have been filled in as mock data (see the table above, ADR-064).

**For comparison**, in alternative A (integration only) the price was EUR 294.00, with the same margin as a new build (34.1 %). It has been rejected.

**Golden case 01** (see `mockdata/golden-case-01.md`): cost EUR 2,309.56, price EUR 4,048.50 (3,502.50 + 546.00 IP fee), contribution EUR 1,738.94, margin 42.95 % (green). The price is above the floor of EUR 3,553.17.

**Test cases T-036 and T-037:** T-036 is reuse (cost 193.79, price 840.00). T-037 is the same as a new build (26 h, cost 1,379.59, price 2,093.00).

**Mock data:** `mockdata/team.json` (salary, loaded cost, internal hourly cost and rate card per role), `mockdata/golden-case-01.md`.
