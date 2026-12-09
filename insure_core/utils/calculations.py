"""Pure insurance arithmetic.

Rating, instalments, pro-rata and short-rate cancellation, endorsement adjustments, policy status,
claim cover checks and settlement, fraud scoring, earned premium and chain-ladder reserving. Nothing
here touches the database, so all of it is unit-tested directly (tests/test_calculations.py).
"""

import calendar
import hashlib
import hmac
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

EPS = 0.005
FREQUENCY_MONTHS = {"Monthly": 1, "Quarterly": 3, "Half-Yearly": 6, "Yearly": 12}
RATING_VARIABLES = ("Insured Age", "Risk Age", "Sum Insured", "Prior Claims", "Zone")


# ---------------------------------------------------------------- numbers and dates
def money(value) -> float:
	"""Round half up to cents (Python's round() rounds half to even)."""
	return float(Decimal(str(float(value or 0))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def pct_of(amount, percent) -> float:
	return float(amount or 0) * float(percent or 0) / 100


def to_date(value) -> date | None:
	if value in (None, ""):
		return None
	if isinstance(value, datetime):
		return value.date()
	if isinstance(value, date):
		return value
	return date.fromisoformat(str(value)[:10])


def add_months(day, months: int) -> date:
	day = to_date(day)
	month_index = day.month - 1 + int(months)
	year, month = day.year + month_index // 12, month_index % 12 + 1
	return date(year, month, min(day.day, calendar.monthrange(year, month)[1]))


def term_end(start, months: int) -> date:
	"""A 12-month policy from 1 March ends on the last day of February."""
	return add_months(start, months) - timedelta(days=1)


def days_inclusive(start, end) -> int:
	return (to_date(end) - to_date(start)).days + 1


def age_on(birth_date, on) -> int | None:
	birth, on = to_date(birth_date), to_date(on)
	if not birth or not on:
		return None
	return on.year - birth.year - ((on.month, on.day) < (birth.month, birth.day))


def months_in_force(start, effective) -> int:
	"""Whole months started since inception: one day into a month counts as the month."""
	start, effective = to_date(start), to_date(effective)
	if effective <= start:
		return 0
	months = (effective.year - start.year) * 12 + effective.month - start.month
	if add_months(start, months) < effective:
		months += 1
	return months


# ---------------------------------------------------------------- no-claim discount
def parse_scale(text) -> list[float]:
	"""'0,10,20' → [0.0, 10.0, 20.0]; raises ValueError on anything else."""
	parts = [p.strip() for p in str(text or "").replace(";", ",").split(",") if p.strip()]
	if not parts:
		return [0.0]
	values = [float(p) for p in parts]
	if any(v < 0 or v >= 100 for v in values):
		raise ValueError("No-claim discounts must be between 0 and 100")
	return values


def ncd_percent(scale, claim_free_years) -> float:
	values = parse_scale(scale) if isinstance(scale, str) else list(scale or [0.0])
	return values[min(max(int(claim_free_years or 0), 0), len(values) - 1)]


def next_claim_free_years(years, claims: int, step_back: int) -> int:
	"""A clean year moves one step up the scale; each claim moves `step_back` steps down."""
	years = int(years or 0)
	if not claims:
		return years + 1
	return max(0, years - int(step_back or 0) * int(claims))


# ---------------------------------------------------------------- rating
def _band_matches(row, value) -> bool:
	if row.get("variable") == "Zone":
		return bool(value) and str(row.get("zone") or "").strip().lower() == str(value).strip().lower()
	low, high = row.get("from_value"), row.get("to_value")
	value = float(value)
	if low not in (None, "") and float(low) and value < float(low):
		return False
	return not (high not in (None, "") and float(high) and value > float(high))


def factor_loading(factors, values: dict) -> dict:
	"""Apply the first matching band of each rating variable.

	`values` maps a variable ("Insured Age", "Zone", ...) to the risk's value; variables without a
	value are skipped. Returns the summed loading %, what applied and why the risk needs referral.
	"""
	total, applied, referrals, seen = 0.0, [], [], set()
	for row in factors or ():
		variable = row.get("variable")
		if variable in seen or values.get(variable) in (None, ""):
			continue
		if not _band_matches(row, values[variable]):
			continue
		seen.add(variable)
		loading = float(row.get("loading_percent") or 0)
		total += loading
		applied.append({"variable": variable, "value": values[variable], "loading_percent": loading})
		if row.get("refer"):
			referrals.append(f"{variable} {values[variable]} needs an underwriter")
	return {"percent": round(total, 4), "applied": applied, "referrals": referrals}


def coverage_limit(cov, sum_insured) -> float:
	if float(cov.get("limit_amount") or 0):
		return money(cov["limit_amount"])
	percent = cov.get("limit_percent")
	percent = 100.0 if percent in (None, "") else float(percent)
	return money(float(sum_insured or 0) * percent / 100)


def coverage_premium(cov, limit) -> float:
	"""Annual premium of one coverage: a rate % of its limit, or a flat amount."""
	if cov.get("rate_type") == "Flat":
		return money(cov.get("rate"))
	return money(pct_of(limit, cov.get("rate")))


def rate_quote(
	coverages,
	sum_insured,
	factors=(),
	values=None,
	ncd_pct=0.0,
	uw_loading_pct=0.0,
	instalment_loading_pct=0.0,
	min_premium=0.0,
	policy_fee=0.0,
	tax_pct=0.0,
	term_months=12,
) -> dict:
	"""Price a risk.

	base (selected coverages, for the term) → rating factors → no-claim discount → underwriter loading
	→ instalment loading → minimum premium; then the policy fee and premium tax on top.
	"""
	notes, rows = [], []
	term_share = float(term_months or 12) / 12
	base = 0.0
	for cov in coverages:
		if not cov.get("selected", 1):
			continue
		limit = (
			float(cov.get("limit"))
			if cov.get("limit") not in (None, "")
			else coverage_limit(cov, sum_insured)
		)
		annual = coverage_premium(cov, limit)
		rows.append({"coverage_code": cov.get("coverage_code"), "limit": money(limit), "premium": annual})
		base += annual * term_share
	base = money(base)
	notes.append(f"Base premium {base:.2f} from {len(rows)} coverage(s) for {term_months} months")

	factors_result = factor_loading(factors, values or {})
	factor_amount = money(pct_of(base, factors_result["percent"]))
	for a in factors_result["applied"]:
		notes.append(f"{a['variable']} {a['value']}: {a['loading_percent']:+g}%")
	after_factors = base + factor_amount

	ncd_amount = money(pct_of(after_factors, ncd_pct))
	if ncd_amount:
		notes.append(f"No-claim discount {float(ncd_pct):g}%: -{ncd_amount:.2f}")
	uw_amount = money(pct_of(after_factors - ncd_amount, uw_loading_pct))
	if uw_amount:
		notes.append(f"Underwriter loading {float(uw_loading_pct):g}%: {uw_amount:+.2f}")
	net = after_factors - ncd_amount + uw_amount
	instalment_amount = money(pct_of(net, instalment_loading_pct))
	if instalment_amount:
		notes.append(f"Instalment loading {float(instalment_loading_pct):g}%: +{instalment_amount:.2f}")
	net = money(net + instalment_amount)

	minimum_applied = False
	if float(min_premium or 0) and net < float(min_premium):
		notes.append(f"Raised to the minimum premium {float(min_premium):.2f}")
		net, minimum_applied = money(min_premium), True

	fee = money(policy_fee)
	tax = money(pct_of(net + fee, tax_pct))
	return {
		"coverages": rows,
		"base_premium": base,
		"factor_percent": factors_result["percent"],
		"factor_amount": factor_amount,
		"ncd_percent": float(ncd_pct or 0),
		"ncd_amount": ncd_amount,
		"uw_loading_percent": float(uw_loading_pct or 0),
		"uw_amount": uw_amount,
		"instalment_loading": instalment_amount,
		"minimum_applied": minimum_applied,
		"net_premium": net,
		"policy_fee": fee,
		"premium_tax": tax,
		"gross_premium": money(net + fee + tax),
		"referrals": factors_result["referrals"],
		"notes": notes,
	}


def referral_reasons(sum_insured, auto_accept_limit, max_sum_insured, factor_referrals=(), extra=()) -> list:
	reasons = list(factor_referrals) + list(extra)
	if float(max_sum_insured or 0) and float(sum_insured or 0) > float(max_sum_insured):
		reasons.append(f"Sum insured is above the product maximum {float(max_sum_insured):.2f}")
	elif float(auto_accept_limit or 0) and float(sum_insured or 0) > float(auto_accept_limit):
		reasons.append(f"Sum insured is above the auto-accept limit {float(auto_accept_limit):.2f}")
	return reasons


def renewal_adjustments(
	claims_in_term, claim_free_years, step_back, claim_loading_pct, loss_ratio, max_loss_ratio
):
	"""What the renewal of an expiring policy inherits from its claims history."""
	claims = int(claims_in_term or 0)
	years = next_claim_free_years(claim_free_years, claims, step_back)
	loading = claims * float(claim_loading_pct or 0)
	notes = [f"{claims} claim(s) in the expiring term: {years} claim-free year(s) at renewal"]
	if loading:
		notes.append(f"Claims loading {loading:g}%")
	refer = bool(float(max_loss_ratio or 0) and loss_ratio is not None and loss_ratio > float(max_loss_ratio))
	if refer:
		notes.append(f"Loss ratio {loss_ratio:.1f}% is above {float(max_loss_ratio):g}%")
	return {"claim_free_years": years, "loading_percent": loading, "refer": refer, "notes": notes}


# ---------------------------------------------------------------- instalments and policy status
def instalment_schedule(start, total, count: int, frequency: str = "Monthly", deposit_pct=None) -> list[dict]:
	"""Due dates every `frequency` from the start; cents left by rounding go on the last instalment."""
	count = 1 if count in (None, "") else int(count)
	if count < 1:
		raise ValueError("At least one instalment is needed")
	step = FREQUENCY_MONTHS.get(frequency or "Monthly")
	if not step:
		raise ValueError(f"Unknown frequency {frequency}")
	total = money(total)
	if count == 1:
		return [{"due_date": to_date(start), "amount": total}]
	if float(deposit_pct or 0):
		first = money(pct_of(total, deposit_pct))
		rest = money((total - first) / (count - 1))
		amounts = [first] + [rest] * (count - 1)
	else:
		amounts = [money(total / count)] * count
	amounts[-1] = money(total - sum(amounts[:-1]))
	return [{"due_date": add_months(start, i * step), "amount": amounts[i]} for i in range(count)]


def paid_to_date(end, instalments) -> date | None:
	"""Cover is paid up to the day before the first instalment that is not fully paid."""
	rows = sorted(instalments, key=lambda r: to_date(r["due_date"]))
	paid_to = None
	for i, row in enumerate(rows):
		if float(row.get("paid_amount") or 0) + EPS < float(row["amount"]):
			return paid_to
		paid_to = to_date(rows[i + 1]["due_date"]) - timedelta(days=1) if i + 1 < len(rows) else to_date(end)
	return paid_to


def policy_state(today, start, end, instalments, grace_days: int) -> tuple[str, date | None]:
	"""Active, In Grace or Lapsed from the oldest unpaid instalment; Expired after the end date.

	An instalment is overdue the day after its due date. Returns the status and the due date of the
	oldest overdue instalment.
	"""
	today = to_date(today)
	if today > to_date(end):
		return "Expired", None
	overdue = [
		to_date(r["due_date"])
		for r in instalments
		if r.get("status") != "Cancelled"
		and to_date(r["due_date"]) < today
		and float(r.get("paid_amount") or 0) + EPS < float(r["amount"])
	]
	if not overdue:
		return "Active", None
	oldest = min(overdue)
	return ("In Grace" if (today - oldest).days <= int(grace_days or 0) else "Lapsed"), oldest


# ---------------------------------------------------------------- mid-term changes
def unexpired_fraction(start, end, effective) -> float:
	"""Share of the policy term from `effective` (inclusive) to the end."""
	total = days_inclusive(start, end)
	if total <= 0:
		return 0.0
	left = days_inclusive(max(to_date(effective), to_date(start)), end)
	return min(max(left / total, 0.0), 1.0)


def endorsement_adjustment(old_net, new_net, start, end, effective) -> float:
	"""Pro-rata charge (+) or refund (-) for the rest of the term."""
	return money((float(new_net or 0) - float(old_net or 0)) * unexpired_fraction(start, end, effective))


def short_rate_retained(table, months: int) -> float:
	"""% of the annual premium kept after `months` in force; 100 past the end of the table."""
	for row in sorted(table or (), key=lambda r: int(r["months_in_force"])):
		if months <= int(row["months_in_force"]):
			return float(row["retained_percent"])
	return 100.0


def cancellation(
	net_premium,
	billed_net,
	start,
	end,
	effective,
	method="Pro Rata",
	short_rate_table=(),
	fee=0.0,
	claims_paid=0.0,
	no_refund_after_claim=True,
	term_months=12,
	pro_rata_earned=None,
) -> dict:
	"""Earned premium at cancellation and what is still owed (+) or refunded (-) on what was billed.

	Pro rata keeps the premium for the days on cover. Short rate keeps the table's % of the annual
	premium (never less than pro rata). With a paid claim the whole premium is earned when the
	product says so. `pro_rata_earned` replaces the pro-rata share when mid-term changes made the
	premium differ across the term (see earned_with_changes).
	"""
	net, billed = float(net_premium or 0), float(billed_net or 0)
	notes = []
	if pro_rata_earned is None:
		pro_rata_earned = net * (1 - unexpired_fraction(start, end, effective))
	if float(claims_paid or 0) and no_refund_after_claim:
		earned = net
		notes.append("A claim was paid: the full premium is earned")
	elif method == "Short Rate":
		months = months_in_force(start, effective)
		kept = short_rate_retained(short_rate_table, months)
		annual = net * 12 / float(term_months or 12)
		earned = min(max(pct_of(annual, kept), pro_rata_earned), net)
		notes.append(f"Short rate: {kept:g}% of the annual premium kept after {months} month(s)")
	else:
		earned = pro_rata_earned
		notes.append(
			f"Pro rata: {days_inclusive(start, end) - days_inclusive(effective, end)} day(s) on cover"
		)
	earned = money(earned)
	charge_fee = money(fee) if billed - earned > EPS else 0.0
	if charge_fee:
		notes.append(f"Cancellation fee {charge_fee:.2f}")
	adjustment = money(earned + charge_fee - billed)
	return {
		"earned": earned,
		"unearned": money(net - earned),
		"fee": charge_fee,
		"adjustment": adjustment,
		"notes": notes,
	}


def earned_with_changes(net, start, end, effective, changes=()) -> float:
	"""Pro-rata premium earned before `effective` when endorsements changed the annual premium.

	`changes` are (effective date, change in the term premium) pairs: each one earns from its own date.
	"""
	total = days_inclusive(start, end)

	def share(since):
		since = max(to_date(since), to_date(start))
		return max((to_date(effective) - since).days, 0) / total

	earned = float(net or 0) * share(start)
	for since, delta in changes:
		earned += float(delta or 0) * share(since)
	return money(earned)


# ---------------------------------------------------------------- claims
def cover_checks(loss_date, reported_on, start, end, waiting_days=0, paid_to=None, grace_days=0, late_days=0):
	"""Why a loss is not covered (blocking) and what an adjuster should look at (warnings)."""
	loss, reported = to_date(loss_date), to_date(reported_on)
	start, end = to_date(start), to_date(end)
	blocking, warnings = [], []
	if reported and loss > reported:
		blocking.append("The loss date is after the date it was reported")
	grace = timedelta(days=int(grace_days or 0))
	if loss < start or loss > end:
		blocking.append(f"The loss date is outside the policy period {start} to {end}")
	else:
		if int(waiting_days or 0) and loss < start + timedelta(days=int(waiting_days)):
			blocking.append(f"The loss falls in the {int(waiting_days)}-day waiting period")
		if paid_to is not None and loss > to_date(paid_to) + grace:
			blocking.append(f"The premium was only paid up to {to_date(paid_to)}")
		elif paid_to is None and loss > start + grace:
			blocking.append("No premium was paid")
	if reported and int(late_days or 0) and (reported - loss).days > int(late_days):
		warnings.append(f"Reported {(reported - loss).days} days after the loss")
	return {"blocking": blocking, "warnings": warnings}


def settlement(assessed, deductible=0.0, deductible_pct=0.0, co_insurance_pct=0.0, limit_left=None) -> dict:
	"""Payable amount: assessed loss - deductible (the higher of fixed and %) - co-insurance, capped at
	what is left of the coverage limit."""
	assessed = float(assessed or 0)
	ded = money(min(max(float(deductible or 0), pct_of(assessed, deductible_pct)), assessed))
	co_ins = money(pct_of(assessed - ded, co_insurance_pct))
	payable = money(assessed - ded - co_ins)
	notes = []
	capped = limit_left is not None and payable > float(limit_left) + EPS
	if capped:
		notes.append(f"Capped at the coverage limit left, {float(limit_left):.2f}")
		payable = money(max(float(limit_left), 0))
	return {
		"deductible": ded,
		"co_insurance": co_ins,
		"payable": max(payable, 0.0),
		"capped": capped,
		"notes": notes,
	}


def fraud_score(facts: dict) -> tuple[int, list[str]]:
	"""Red flags with weights; a score, not a verdict."""
	score, flags = 0, []

	def flag(points, text):
		nonlocal score
		score += points
		flags.append(f"{text} (+{points})")

	since_start = facts.get("days_since_inception")
	if since_start is not None and since_start <= 30:
		flag(25, "Loss within 30 days of the policy start")
	elif since_start is not None and since_start <= 60:
		flag(10, "Loss within 60 days of the policy start")
	to_expiry = facts.get("days_to_expiry")
	if to_expiry is not None and 0 <= to_expiry <= 30:
		flag(10, "Loss in the last 30 days of cover")
	delay = facts.get("reporting_delay_days") or 0
	if delay > 30:
		flag(15, f"Reported {delay} days late")
	elif delay > 14:
		flag(8, f"Reported {delay} days after the loss")
	prior = int(facts.get("prior_claims_12m") or 0)
	if prior:
		flag(min(prior * 10, 30), f"{prior} other claim(s) in 12 months")
	ratio = facts.get("claimed_to_sum_insured")
	if ratio is not None and ratio > 0.9:
		flag(20, "Claim is over 90% of the sum insured")
	elif ratio is not None and ratio > 0.7:
		flag(10, "Claim is over 70% of the sum insured")
	raised = facts.get("days_since_cover_increase")
	if raised is not None and raised <= 60:
		flag(20, "Sum insured or cover raised shortly before the loss")
	if facts.get("premium_overdue"):
		flag(15, "Premium was overdue at the loss date")
	claimed = float(facts.get("claimed_amount") or 0)
	if claimed >= 5000 and claimed % 1000 == 0:
		flag(5, "Round claimed amount")
	if facts.get("no_documents"):
		flag(10, "No documents attached")
	return min(score, 100), flags


# ---------------------------------------------------------------- money in and out
def allocate_oldest_first(amount, invoices) -> tuple[list[dict], float]:
	"""Spread a payment over outstanding invoices by due date."""
	left, out = money(amount), []
	for inv in sorted(invoices, key=lambda r: (to_date(r["due_date"]), r["name"])):
		if left <= EPS:
			break
		take = money(min(left, float(inv["outstanding"])))
		if take > EPS:
			out.append({"invoice": inv["name"], "allocated_amount": take})
			left = money(left - take)
	return out, left


def premium_basis(allocated, net_premium, grand_total) -> float:
	"""The net premium inside a payment: commission is not paid on fees and tax."""
	if not float(grand_total or 0):
		return 0.0
	return money(float(allocated or 0) * float(net_premium or 0) / float(grand_total))


def invoice_status(grand_total, outstanding, due_date, today) -> str:
	grand_total, outstanding = float(grand_total or 0), float(outstanding or 0)
	if grand_total < -EPS:
		return "Refunded" if abs(outstanding) <= EPS else "Refund Due"
	if outstanding <= EPS:
		return "Paid"
	if to_date(due_date) < to_date(today):
		return "Overdue"
	return "Partly Paid" if outstanding + EPS < grand_total else "Unpaid"


def ageing_bucket(days_overdue: int) -> str:
	if days_overdue <= 0:
		return "Not Due"
	if days_overdue <= 30:
		return "1-30"
	if days_overdue <= 60:
		return "31-60"
	if days_overdue <= 90:
		return "61-90"
	return "Over 90"


# ---------------------------------------------------------------- reserving and ratios
def earned_share(start, end, period_from, period_to) -> float:
	"""Share of a policy's premium earned between two dates (1/365th method)."""
	start, end = to_date(start), to_date(end)
	low, high = max(start, to_date(period_from)), min(end, to_date(period_to))
	if high < low:
		return 0.0
	return days_inclusive(low, high) / days_inclusive(start, end)


def unearned_premium(net, start, end, as_on) -> float:
	"""Premium for the cover still to come after `as_on`."""
	as_on, start, end = to_date(as_on), to_date(start), to_date(end)
	if as_on < start:
		return money(net)
	if as_on >= end:
		return 0.0
	return money(
		float(net or 0) * days_inclusive(as_on + timedelta(days=1), end) / days_inclusive(start, end)
	)


def loss_ratio(incurred, earned) -> float | None:
	return round(float(incurred or 0) * 100 / float(earned), 1) if float(earned or 0) else None


def cumulative(incremental) -> list[float]:
	out, running = [], 0.0
	for value in incremental:
		running += float(value or 0)
		out.append(money(running))
	return out


def chain_ladder(triangle: dict) -> dict:
	"""Volume-weighted chain ladder on a cumulative triangle {origin: [age 1, age 2, ...]}.

	Returns the age-to-age factors and, per origin, the latest value, the cumulative development
	factor to ultimate, the ultimate and the reserve still to develop (IBNR plus case development).
	"""
	origins = sorted(triangle)
	width = max((len(v) for v in triangle.values()), default=0)
	factors = []
	for k in range(width - 1):
		pairs = [(triangle[o][k], triangle[o][k + 1]) for o in origins if len(triangle[o]) > k + 1]
		low = sum(float(a) for a, _b in pairs)
		factors.append(sum(float(b) for _a, b in pairs) / low if low else 1.0)
	rows = []
	for origin in origins:
		values = triangle[origin]
		if not values:
			continue
		age = len(values)
		cdf = 1.0
		for f in factors[age - 1 :]:
			cdf *= f
		latest = float(values[-1])
		ultimate = money(latest * cdf)
		rows.append(
			{
				"origin": origin,
				"age": age,
				"latest": money(latest),
				"cdf": round(cdf, 4),
				"ultimate": ultimate,
				"reserve": money(ultimate - latest),
			}
		)
	return {"factors": [round(f, 4) for f in factors], "rows": rows}


# ---------------------------------------------------------------- misc
def shares_problem(shares) -> str | None:
	total = round(sum(float(s or 0) for s in shares), 2)
	if shares and abs(total - 100) > 0.01:
		return f"Beneficiary shares add up to {total:g}%, not 100%"
	return None


def verification_code(policy_name: str, secret: str) -> str:
	"""A short code printed on the certificate; only the server can make it."""
	digest = hmac.new(str(secret).encode(), str(policy_name).encode(), hashlib.sha256).hexdigest().upper()
	return f"{digest[:4]}-{digest[4:8]}-{digest[8:12]}"
