# Golden case 01: Fjordvik Reiseservice (synthetic)

Everything in this document is fictitious. Used as the answer key for the agent chain and for test T-041.

## Input: meeting minutes (simplified transcription)

**Customer (Marte, managing director):** We want a simple customer portal where our customers can log in and see their bookings. We also need a small admin page where we can see all bookings.

**Consultant:** Is login with email and password enough?

**Customer:** Yes, that is enough. No social login.

**Customer:** A mobile app is not relevant now. Maybe later, but not this time.

**Customer:** We would like to start as soon as possible. We have not quantified a budget. I decide myself.

## Expected output

**Requirements (Scope & Requirements):**
1. Customer portal with login (email and password).
2. Booking overview for the logged-in customer.
3. Admin page with an overview of all bookings.

**Exclusions:** Mobile app (deferred, source: the meeting). Social login.

**Open questions:** Number of customers and bookings (affects performance). Desired end date.

**Architecture (Solution Architect):** Reuse `auth-basic` for login. The admin page is built new. `admin-dashboard-template` was assessed, but not used in the golden case.

**Estimate (Estimation):**

| Task | Type | Hours | Role | Internal hourly cost | Customer rate |
| --- | --- | --- | --- | --- | --- |
| Authentication (reuse of `auth-basic`) | Reuse | 4 | senior | 46.14 | 70 |
| Booking overview (UI, portal and admin) | New | 24 | mid | 26.39 | 40 |
| API endpoints | New | 12 | mid | 26.39 | 40 |
| Design | New | 10 | designer | 29.62 | 45 |
| Testing and quality assurance | New | 12 | tester | 23.07 | 35 |
| Project management | New | 8 | pm | 39.59 | 60 |

**Resource plan (Resource Planning), with `mockdata/team.json`:** The designer is booked on PRJ-A until 15 January 2027 and is free from 18 January to 5 February. 10 hours of design fit. The mid developer is booked on PRJ-B until 22 January, so development work starts 25 January 2027 at the earliest. The senior has 50 % free until 29 January, and 4 hours fit. No overbooking.

**Finance (Financial, only via the calculator):** Internal cost from monthly salary, customer price from the rate card (see `docs/06`, chapter 11). Reuse is priced on integration hours + 30 % IP fee (ADR-057, rule set in `docs/06` ch. 12).

| Item | Cost (EUR) | Price (EUR) |
| --- | --- | --- |
| New work, hours × rate | 1,839.80 | 2,790.00 |
| Buffer 15 % on new work | 275.97 | 418.50 |
| Reuse, hours × rate | 184.56 | 280.00 |
| Buffer 5 % on reuse | 9.23 | 14.00 |
| IP fee on reuse (30 % × 26 h × 70) | 0.00 | 546.00 |
| Total | 2,309.56 | 4,048.50 |
| Contribution | | 1,738.94 |
| Margin | | 42.95 % (green) |
| Minimum price (cost / 0.65) | | 3,553.17 |

The price is above the minimum price, and the margin status is green.

**Risk & Quality (light):** No red findings. Green margin (42.95 %). Notes: the end date has not been clarified, and the number of bookings is unknown.

**Proposal (Proposal):** Filled into `proposal-template.md` with the sections summary, scope, exclusions, timeline and price. The price is EUR 4,048.50. No rate, buffer or margin appears in the document. Stops for approval before anything is sent.
