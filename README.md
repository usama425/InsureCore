<div align="center">

<img src="insure_core/public/images/insurecore-logo.svg" width="72" alt="InsureCore logo">

# InsureCore

**Insurance core on Frappe: from quote to claim**

Products & Rating · Quotes & Underwriting Referrals · Policies & Instalments · Endorsements & Cancellations · Renewals with No-Claim Discount · Premium Billing & Commission · Claims, Reserves & Recoveries · Fraud Flags · Chain-Ladder IBNR · Policyholder Portal

![Frappe](https://img.shields.io/badge/Frappe-v14%20%7C%20v15%20%7C%20v16-0089FF?logo=frappe&logoColor=white)
![ERPNext](https://img.shields.io/badge/ERPNext-optional-2F9E44)
![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-yellow)

</div>

---

InsureCore is a policy administration, billing and claims system for a small insurer, a takaful operator or a managing general agent. It runs on plain Frappe. With ERPNext installed, premiums, receipts, refunds, claim payments, recoveries and commission also become draft Journal Entries for the accountant.

Products are built from coverages and rating factors. Quotes outside the product's appetite are referred to an underwriter. Issued policies are billed in instalments and fall into grace and then lapse when unpaid. Mid-term changes are charged or refunded pro rata. Renewals carry the no-claim discount forward. Claims are checked against cover, scored for fraud, settled after the deductible and co-insurance up to the limit left, and reserved on a ledger, so the loss ratio and the IBNR are always one report away.

## Table of contents

- [Features](#features)
- [How a policy flows](#how-a-policy-flows)
- [Modules and DocTypes](#modules-and-doctypes)
- [Installation](#installation)
- [Getting started](#getting-started)
- [The insurance math](#the-insurance-math)
- [Claims](#claims)
- [Accounting (optional ERPNext)](#accounting-optional-erpnext)
- [Policyholder portal](#policyholder-portal)
- [Roles and permissions](#roles-and-permissions)
- [Reports, pages and print formats](#reports-pages-and-print-formats)
- [Automation](#automation)
- [Running tests](#running-tests)
- [Project structure](#project-structure)
- [Technical highlights](#technical-highlights)
- [Roadmap](#roadmap)
- [License](#license)

## Features

### Products and rating
- Lines of business (motor, property, health, travel, marine, liability) with codes and risk types.
- Products made of **coverages**. Each coverage has:
  - a rate: a percent of its limit, or a flat premium
  - a limit: a percent of the sum insured, or a fixed amount
  - a fixed and/or percentage deductible
  - co-insurance
  - a mandatory flag
- **Rating factors** in bands: insured age, risk age, sum insured, prior claims and zone. Each band carries a loading or a discount, and can force a referral.
- A **no-claim discount** scale, the steps lost per claim, a renewal loading per claim, and a loss-ratio limit for renewals.
- Term, minimum premium, maximum sum insured, an auto-accept limit and a waiting period.
- Cancellation terms:
  - pro rata or short rate (with its table)
  - a cancellation fee
  - "no refund after a paid claim"
- **Instalment plans** (monthly, quarterly, half-yearly) with an instalment loading and a first-instalment percentage.

### Underwriting
- Quotes copy the product's coverages, rate them, and show how the premium was built: base, factors, NCD, underwriter loading, instalment loading, minimum premium, fee and premium tax.
- A risk outside the appetite (above the auto-accept limit, or matching a referral band) goes to an **Insure Referral**. The underwriter approves it, with an extra loading and special conditions, or declines it.
- Quotes expire after the validity period. An accepted quote becomes a policy in one click.
- A **Premium Calculator** desk page and a public **Get a Quote** page price a risk without saving anything.

### Policies
- Issued from the accepted quote, so price and cover cannot drift.
- The instalment schedule is built from the gross premium. A verification code is printed on the certificate with a QR code.
- **Status follows the money** every night: Active, In Grace (an instalment overdue within the grace period), Lapsed (reinstated by paying within the window), Expired, Renewed.
- **Endorsements** change a policy in place:
  - sum insured, coverages added or removed, risk items, or policyholder details
  - each change is re-rated with the original quote's rates and charged or refunded pro rata
  - a snapshot is kept, so cancelling the latest endorsement restores the policy exactly
- **Cancellation** keeps the earned premium:
  - pro rata, exact even when earlier endorsements changed the premium mid-term
  - or short rate, never less than pro rata
  - then charges or refunds the difference against what was billed

### Renewals
- Renewal quotes are made automatically ahead of expiry, carrying the claims history:
  - one more claim-free year, or steps back per claim
  - the product's loading per claim
  - a referral when the expiring loss ratio is too high
- Claim-free renewals can be quoted without referral.

### Billing and commission
- Instalments are invoiced before they fall due (the first one at issue).
- Receipts are allocated to invoices oldest first.
- Refunds become negative invoices:
  - first set against what the policyholder owes, through a **credit note** receipt
  - the rest paid out with "Mark Refunded"
- Agents earn commission on the **net premium inside each payment** (not on fees and tax), at product or renewal rates or their own override. Refunds claw it back. Commission is paid through **Commission Statements**.

### Claims
- First notice of loss on the desk or the portal, with documents.
- Automatic cover checks:
  - loss inside the period
  - waiting period
  - premium paid to the loss date plus grace
  - cancellation
  - late reporting
- A **fraud score** from red flags, with a review gate before payment. The red flags:
  - a loss soon after inception or near expiry
  - late reporting
  - frequent claims
  - a claim near the sum insured
  - cover raised shortly before the loss
  - premium overdue
  - round amounts
  - no documents
- Assessment lines lead to a settlement: the deductible (the higher of fixed and %), then co-insurance, then a cap at the **limit left** on the coverage after other claims.
- An adjuster approval limit; above it an Insure Manager approves.
- A **reserve ledger**: every reserve move is a row. The moves are initial, assessment, payment, recovery, adjustment, closure and reopening.
- Payments, partial or final, and recoveries: salvage, subrogation, reinsurance, excess.
- Assignment to the adjuster with the fewest open claims, decision due dates, and a live **Claims Board**.

## How a policy flows

```
Product ──► Quote ──(issue)──► Quoted ──(accept)──► Policy (draft) ──(submit)──► Active
              │                                                        │
              └──(outside appetite)──► Referral ──(approve + loading)──┘
Active ──(instalment unpaid)──► In Grace ──(after grace)──► Lapsed ──(paid in window)──► Active
Active ──(endorsement)──► re-rated, charged or refunded pro rata
Active ──(renewal quote ahead of expiry)──► new Policy ──► old one: Renewed
Claim: Reported ──► Under Assessment ──► (Pending Approval) ──► Approved ──► Partly Paid ──► Settled ──► Closed
                                     └──► Rejected / Withdrawn
```

## Modules and DocTypes

| Module | DocTypes |
|---|---|
| **Insure Setup** | InsureCore Settings, Insure Line, Insure Product (+ Product Coverage, Rating Factor, Short Rate), Insure Instalment Plan |
| **Insure Parties** | Insure Policyholder, Insure Agent (+ Agent Rate), Insure Beneficiary |
| **Insure Underwriting** | Insure Quote (+ Quote Coverage, Risk Item), Insure Referral |
| **Insure Policies** | Insure Policy (+ Policy Coverage, Instalment), Insure Endorsement (+ Endorsement Coverage) |
| **Insure Billing** | Insure Premium Invoice, Insure Premium Receipt (+ Receipt Allocation), Insure Commission, Insure Commission Statement (+ Statement Line) |
| **Insure Claims** | Insure Claim (+ Claim Item, Claim Document), Insure Claim Reserve, Insure Claim Payment, Insure Claim Recovery |

That is 32 DocTypes, all prefixed "Insure" so they never clash with ERPNext, HRMS or Healthcare.

## Installation

Use the branch that matches your bench:

| Branch | Frappe | Python |
|---|---|---|
| [`version-16`](https://github.com/usama425/InsureCore/tree/version-16) | v16 | 3.14 |
| [`version-15`](https://github.com/usama425/InsureCore/tree/version-15) | v15 | 3.10 or newer |
| [`version-14`](https://github.com/usama425/InsureCore/tree/version-14) | v14 | 3.10 or newer |

```bash
cd ~/frappe-bench
bench get-app https://github.com/usama425/InsureCore --branch version-16   # or version-15 / version-14

bench --site your-site.local install-app insure_core
bench --site your-site.local migrate
```

On install, InsureCore adds:
- **Roles**: Insure Manager, Insure Underwriter, Insure Claims Adjuster, Insure Billing Officer, Insure Agent and Insure Policyholder (website).
- **Lines of business**: Motor, Property, Health, Travel, Marine Cargo and Liability.
- **Instalment plans**: single payment, half-yearly, quarterly and ten monthly instalments.
- **Settings**: the system currency and an insurer name.
- **With ERPNext**:
  - an Accounting tab in the settings
  - the Customer, Supplier and Journal Entry links on InsureCore's records
  - read access for the posting roles to Account, Cost Center, Company, Customer and Supplier

## Getting started

1. Open **InsureCore Settings**. Set the insurer name, policy fee, premium tax, grace period, quote validity, adjuster approval limit and fraud review score.
2. Click **Load Demo Data** (Insure Manager) to explore with:
   - three products, two agents and eight policyholders
   - ten months of policies, paid, late and lapsed instalments
   - an endorsement, a settled claim with a salvage recovery, a rejected claim and an open one
   - a referred quote and a commission statement
3. Or build your own:
   - **Insure Product** → coverages, rating factors, NCD scale, cancellation terms.
   - **Insure Policyholder** → **New Quote** → **Issue Quote** → **Accept** → **Make Policy** → submit.
   - Take payment with **Insure Premium Receipt**. Leave the allocations empty to pay the oldest invoices first.
   - Report a claim from the policy, then **Start Assessment** → add assessment lines → **Assess** → **Pay**.
4. Watch the **Insurance Cockpit** and the **Claims Board**.

## The insurance math

Everything below lives in `insure_core/utils/calculations.py`. It has no database access and is covered by 39 unit tests.

| Topic | Rule |
|---|---|
| Rating | base = Σ selected coverages (rate % of limit, or flat) × term/12 → + rating factors → − NCD → + underwriter loading → + instalment loading → at least the minimum premium; then fee and tax |
| Rating factors | the first matching band of each variable applies; empty bounds are open; zone matches by name |
| NCD | `scale[min(claim-free years, len-1)]`; a clean year steps up, each claim steps back `ncd_step_back` |
| Instalments | equal (or a first-instalment %), every 1/3/6 months, rounding left on the last |
| Paid to | the day before the first instalment that is not fully paid |
| Status | the oldest unpaid instalment that is due: within grace → In Grace; beyond → Lapsed |
| Endorsement | (new annual net − old) × unexpired fraction (days left ÷ days in term) |
| Cancellation | pro rata = premium × days on cover ÷ term days, piecewise across earlier endorsements; short rate = table % of the annual premium, never below pro rata; full premium kept after a paid claim if the product says so; adjustment = earned + fee − billed |
| Settlement | deductible = max(fixed, % × assessed); co-insurance on the rest; capped at the limit left |
| Fraud score | weighted red flags, capped at 100; at or above the review score the claim needs "Review Done" before payment |
| Earned / UPR | 1/365th method; unearned premium reserve = premium × days after the date ÷ term days |
| Loss ratio | incurred (paid + reserve − recoveries) ÷ earned premium |
| Chain ladder | volume-weighted age-to-age factors on the cumulative paid triangle → ultimate per accident year → IBNR = ultimate − paid − case reserves |

## Claims

- **Cover checks** run on every save. A blocking problem stops assessment; warnings are shown to the adjuster.
- **Assess** computes the settlement. Above the adjuster limit, or with unreviewed fraud flags, the claim waits for a manager.
- **Reserve**:
  - opens at the claimed amount
  - becomes the settlement on assessment
  - drops with each payment
  - goes to zero on final payment, rejection, withdrawal or closure
  - each move is an **Insure Claim Reserve** row
- **Payments** update the policy's paid claims per coverage, so the next claim on that coverage sees a smaller limit.
- Rejection and approval letters print from the claim. The policyholder gets them by email and on the portal.

## Accounting (optional ERPNext)

Tick **Post to ERPNext** and fill in the accounts. Each document then creates a **draft** Journal Entry:

| Document | Entry |
|---|---|
| Premium invoice | Dr receivable (policyholder's Customer) / Cr premium income, fee income, premium tax |
| Refund invoice | the reverse |
| Premium receipt | Dr bank / Cr receivable (credit notes post nothing) |
| Refund paid out | Dr receivable / Cr bank |
| Claim payment | Dr claims expense / Cr bank |
| Claim recovery | Dr bank / Cr recoveries |
| Commission statement | Dr commission expense / Cr commission payable (agent's Supplier) |

Customers and Suppliers are created on first use.

A draft entry is deleted with its document. A submitted one must be cancelled in accounts first.

Cancelling an entry in accounts frees the InsureCore document.

## Policyholder portal

| Page | What it does |
|---|---|
| `/my-policies` | Policies with status, cover dates and what is owed |
| `/my-policies/<policy>` | Cover, risk items, invoices, claims; PDFs of the schedule, certificate and invoices |
| `/file-claim` | Report a loss with photos and documents (rate-limited, duplicate-checked) |
| `/my-claims` | Claims with status, settlement and the decision letter |
| `/get-quote` | Public calculator for products sold online; "Send me a firm quote" creates the policyholder and an issued (or referred) quote |
| `/verify-policy` | Anyone can check a certificate by policy number and code (HMAC of the policy number with the site key) |

## Roles and permissions

| Role | Can |
|---|---|
| Insure Manager | everything; approves claims above the adjuster limit, reopens claims, decides referrals |
| Insure Underwriter | quotes, referrals, policies and endorsements |
| Insure Claims Adjuster | claims, assessments, reserves, payments and recoveries |
| Insure Billing Officer | invoices, receipts, refunds and commission statements |
| Insure Agent | their own policyholders, quotes, policies, claims and commission (row-level) |
| Insure Policyholder | the portal: their own policies, invoices, receipts and claims |

Row-level access is enforced by `permission_query_conditions` and `has_permission` hooks (`utils/permissions.py`).

## Reports, pages and print formats

**Desk pages**
- **Insurance Cockpit**:
  - KPIs: in force, grace, lapsed, written, earned, incurred, loss ratio, overdue premium, open claims, reserves, fraud reviews, referrals, renewals
  - a 12-month chart of written premium against incurred claims
  - the book by line, and work queues
- **Claims Board**: claims in columns by status, live via Socket.io, with overdue decisions and fraud flags marked.
- **Premium Calculator**: rate any risk, then create the quote.

**Script reports**

| Report | Shows |
|---|---|
| Insure Premium Register | invoices with net, fee, tax, paid and outstanding; by line |
| Insure Premium Ageing | outstanding premium in 0/30/60/90+ buckets by policyholder or policy |
| Insure Agent Production | new and renewal policies, premium, commission and the loss ratio of each agent's book |
| Insure Earned Premium | written, earned and the unearned premium reserve by product, line or policy |
| Insure Renewals Due | expiring policies, renewal quote status, new NCD and premium change |
| Insure Claims Register | claims with reserves, paid, recovered, incurred, fraud score and days to decision |
| Insure Loss Ratio | earned premium vs incurred claims by product or line |
| Insure Loss Triangle | paid development triangle, chain-ladder factors, ultimate, case reserves and IBNR |

**Print formats**:
- Quote
- Policy Schedule (with the wording)
- Certificate of Insurance (QR verification)
- Endorsement
- Premium Invoice / Credit Note
- Premium Receipt
- Claim Settlement / Decision Letter
- Commission Statement

**Workspace**: InsureCore, with 7 number cards, 4 charts and shortcuts. On v16 there is also a Dock with one sidebar per module.

## Automation

| When | Job |
|---|---|
| 01:30 daily | expire quotes, invoice upcoming instalments, mark overdue invoices, refresh policy status (grace, lapse, expiry), create renewal quotes, refresh agent figures |
| 08:00 daily | premium due reminders, claim decision reminders, the managers' digest |

Each item runs in its own savepoint, so one bad record never stops the batch.

Emails cover:
- quote
- policy issued (schedule attached)
- premium due
- grace and lapse notices
- renewal quote
- claim received
- claim decision (letter attached)
- the daily digest

## Running tests

```bash
# pure math: no site needed
python -m unittest insure_core.tests.test_calculations

# integration tests on a test site
bench --site test_site set-config allow_tests true
bench --site test_site run-tests --app insure_core
```

The integration tests cover:
- quote rating, mandatory coverage and the referral round trip
- the instalment schedule and first invoice
- payment, paid-to date and commission
- grace and lapse
- endorsement charge and cancellation refund, and restoring a policy by cancelling its endorsement
- refunds set against unpaid premium
- claim settlement with the reserve history, the unpaid-premium cover check and the payment cap
- agent row-level access

## Project structure

```
insure_core/
├── insure_setup/          settings, lines, products, instalment plans
├── insure_parties/        policyholders, agents
├── insure_underwriting/   quotes, referrals, Premium Calculator page
├── insure_policies/       policies, endorsements, Insurance Cockpit page, workspace
├── insure_billing/        invoices, receipts, commission, statements
├── insure_claims/         claims, reserves, payments, recoveries, Claims Board page
├── utils/
│   ├── calculations.py    pure insurance math (unit-tested)
│   ├── underwriting.py    rating, referrals, quote life
│   ├── policies.py        issue, schedule, status
│   ├── endorsements.py    re-rating, pro rata, cancellation, snapshots
│   ├── renewals.py        renewal quotes with NCD and claims loading
│   ├── billing.py         invoices, receipts, credit notes, commission
│   ├── claims.py          cover checks, fraud score, settlement, reserves
│   ├── accounting.py      optional ERPNext Journal Entries
│   ├── earned.py          earned premium and UPR for reports
│   └── permissions.py     agent and policyholder row-level access
├── portal.py, www/        policyholder portal and public pages
├── api.py                 desk endpoints
└── tasks.py               scheduled jobs
```

## Technical highlights

- **Single source of truth for price**: a policy copies its accepted quote and endorsements re-rate with the quote's own rates, so premiums never drift from what was sold.
- **Exact earned premium**: cancellations compute pro-rata premium piecewise across mid-term changes, and short rate never earns less than pro rata.
- **Reversible endorsements**: each one stores a snapshot. Cancelling the latest puts coverages, risk items, premium and status back, together with its invoice and any credit note.
- **Commission on what was really paid**: every receipt allocation splits out the net premium, and refunds claw back automatically.
- **Reserving you can audit**: an append-only reserve ledger, incurred = paid + reserve − recoveries, and a chain-ladder triangle for IBNR.
- **Tamper-evident certificates**: an HMAC verification code with a QR code, checked on a public page that masks the insured's name.
- **Version-aware**: one code base for Frappe v14, v15 and v16. Only the pins and desk links differ per branch, and v16 adds the Dock.

## Roadmap

- [ ] Reinsurance treaties (quota share, surplus) with cessions per policy
- [ ] Payment gateway for portal premium payments
- [ ] Co-insurance between insurers and fronting
- [ ] IFRS 17 measurement groups
- [ ] Claims triage with photo damage estimates

## Contributing

Bug reports, ideas and pull requests are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md) for the development setup, code style and how to run the tests, and use the [issue forms](https://github.com/usama425/InsureCore/issues/new/choose) to report a bug or request a feature.

Security problems should be reported privately as described in [SECURITY.md](SECURITY.md).

## License

MIT. See [license.txt](license.txt).
