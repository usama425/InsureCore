"""Claims: first notice of loss, cover checks, fraud score, assessment, approval, reserves and payments.

Reported → Under Assessment → (Pending Approval →) Approved → Partly Paid → Settled → Closed, with
Rejected and Withdrawn on the side; a manager can reopen a closed claim.

The reserve is what the insurer still expects to pay. It opens at the claimed amount, becomes the
settlement amount when the claim is assessed, goes down with every payment and to nothing when the
claim is settled, rejected or withdrawn. Every move is an Insure Claim Reserve row, so the reserve at
any date can be rebuilt. Incurred = paid + reserve - recoveries, which drives the loss ratio.
"""

import frappe
from frappe import _
from frappe.utils import add_days, cint, date_diff, flt, getdate, now_datetime, nowdate

from insure_core.utils import calculations as calc
from insure_core.utils.roles import ADJUSTER, MANAGER, has_any, is_manager, require
from insure_core.utils.settings import setting, setting_float, setting_int

OPEN = ("Reported", "Under Assessment", "Pending Approval", "Approved", "Partly Paid")
DECIDED = ("Approved", "Partly Paid", "Settled")
LOCKED_FIELDS = ("policy", "coverage_code", "loss_date", "claimed_amount")


# ---------------------------------------------------------------- validate
def validate_claim(doc) -> None:
	policy = frappe.get_doc("Insure Policy", doc.policy)
	if policy.docstatus != 1:
		frappe.throw(_("Policy {0} is not issued.").format(doc.policy))
	cov = next((c for c in policy.coverages if c.coverage_code == doc.coverage_code), None)
	if not cov:
		frappe.throw(_("Policy {0} has no coverage {1}.").format(doc.policy, doc.coverage_code))
	doc.coverage_name = cov.coverage_name
	if getdate(doc.loss_date) > getdate(nowdate()):
		frappe.throw(_("The loss date is in the future."))
	if flt(doc.claimed_amount) <= 0:
		frappe.throw(_("Enter the amount claimed."))
	if not doc.is_new() and doc.status not in ("Reported", "Under Assessment"):
		changed = [f for f in LOCKED_FIELDS if doc.has_value_changed(f)]
		if changed:
			frappe.throw(
				_("The claim was decided: {0} cannot change.").format(
					", ".join(_(doc.meta.get_label(f)) for f in changed)
				)
			)
	for row in doc.items:
		if flt(row.claimed) < 0 or flt(row.assessed) < 0:
			frappe.throw(_("Row {0}: amounts cannot be negative.").format(row.idx))
	run_checks(doc, policy)
	if doc.status in ("Reported", "Under Assessment"):
		assess(doc, policy, cov)


def run_checks(doc, policy) -> None:
	checks = calc.cover_checks(
		doc.loss_date,
		doc.reported_on,
		policy.start_date,
		policy.end_date,
		frappe.db.get_value("Insure Product", policy.product, "waiting_period_days")
		if not policy.is_renewal
		else 0,
		policy.paid_to_date,
		setting_int("grace_days", 30),
		setting_int("late_reporting_days", 30),
	)
	if (
		policy.status == "Cancelled"
		and policy.cancelled_on
		and getdate(doc.loss_date) >= getdate(policy.cancelled_on)
	):
		checks["blocking"].append(
			_("The policy was cancelled from {0}").format(frappe.format(policy.cancelled_on, "Date"))
		)
	lines = [f"✗ {_(m)}" for m in checks["blocking"]] + [f"! {_(m)}" for m in checks["warnings"]]
	doc.check_notes = "\n".join(lines) or _("Cover checks passed")
	doc.flags.cover_problems = checks["blocking"]
	score, flags = calc.fraud_score(fraud_facts(doc, policy))
	doc.fraud_score = score
	doc.fraud_flags = "\n".join(flags)
	doc.needs_review = 1 if score >= setting_int("fraud_review_score", 50) else 0


def fraud_facts(doc, policy) -> dict:
	loss = getdate(doc.loss_date)
	year_ago = add_days(loss, -365)
	prior = frappe.db.count(
		"Insure Claim",
		{
			"policyholder": policy.policyholder,
			"name": ("!=", doc.name or ""),
			"loss_date": ("between", (year_ago, loss)),
			"status": ("not in", ("Withdrawn",)),
		},
	)
	raised = frappe.get_all(
		"Insure Endorsement",
		filters={
			"policy": policy.name,
			"docstatus": 1,
			"effective_date": ("<=", loss),
			"endorsement_type": ("in", ("Change Sum Insured", "Add or Remove Coverage")),
		},
		fields=["effective_date", "old_annual_premium", "new_annual_premium"],
		order_by="effective_date desc",
	)
	raised = [r for r in raised if flt(r.new_annual_premium) > flt(r.old_annual_premium)]
	limit = next((flt(c.limit_amount) for c in policy.coverages if c.coverage_code == doc.coverage_code), 0)
	return {
		"days_since_inception": None if policy.is_renewal else date_diff(loss, policy.start_date),
		"days_to_expiry": date_diff(policy.end_date, loss),
		"reporting_delay_days": date_diff(doc.reported_on, loss),
		"prior_claims_12m": prior,
		"claimed_to_sum_insured": flt(doc.claimed_amount) / limit if limit else None,
		"days_since_cover_increase": date_diff(loss, raised[0].effective_date) if raised else None,
		"premium_overdue": not policy.paid_to_date or getdate(policy.paid_to_date) < loss,
		"claimed_amount": doc.claimed_amount,
		"no_documents": not any(d.attachment for d in doc.documents),
	}


def limit_left(policy, cov, claim_name=None) -> float:
	"""The coverage limit less what other claims were paid or are approved to be paid."""
	others = frappe.db.sql(
		"""select coalesce(sum(case when status in ('Approved', 'Partly Paid') then approved_amount else paid_amount end), 0)
		from `tabInsure Claim` where policy = %s and coverage_code = %s and name != %s
			and status in ('Approved', 'Partly Paid', 'Settled', 'Closed')""",
		(policy.name, cov.coverage_code, claim_name or ""),
	)[0][0]
	return calc.money(flt(cov.limit_amount) - flt(others))


def assess(doc, policy, cov) -> None:
	"""The settlement amount from the assessed loss, the deductible, co-insurance and the limit left."""
	assessed = sum(flt(r.assessed) for r in doc.items) if doc.items else 0
	result = calc.settlement(
		assessed,
		cov.deductible,
		cov.deductible_percent,
		cov.co_insurance_percent,
		limit_left(policy, cov, doc.name),
	)
	doc.assessed_amount = calc.money(assessed)
	doc.deductible_amount = result["deductible"]
	doc.co_insurance_amount = result["co_insurance"]
	doc.limit_available = limit_left(policy, cov, doc.name)
	doc.approved_amount = result["payable"]
	doc.settlement_notes = "\n".join(_(n) for n in result["notes"])


# ---------------------------------------------------------------- reserve
def set_reserve(doc, new_reserve, reason: str, notes: str | None = None) -> None:
	new_reserve = calc.money(max(flt(new_reserve), 0))
	movement = calc.money(new_reserve - flt(doc.reserve_amount))
	if abs(movement) >= calc.EPS:
		frappe.get_doc(
			{
				"doctype": "Insure Claim Reserve",
				"claim": doc.name,
				"posting_date": nowdate(),
				"reason": reason,
				"movement": movement,
				"reserve_after": new_reserve,
				"notes": notes,
			}
		).insert(ignore_permissions=True)
	doc.reserve_amount = new_reserve
	doc.incurred_amount = calc.money(flt(doc.paid_amount) + new_reserve - flt(doc.recovered_amount))
	doc.db_set(
		{"reserve_amount": doc.reserve_amount, "incurred_amount": doc.incurred_amount}, update_modified=False
	)


def after_insert(doc) -> None:
	doc.db_set(
		"decision_due", add_days(doc.reported_on, setting_int("claim_sla_days", 15)), update_modified=False
	)
	set_reserve(doc, doc.claimed_amount, "Initial")
	if not doc.adjuster:
		user = pick_adjuster()
		if user:
			doc.db_set("adjuster", user, update_modified=False)
			assign(doc, user)
	refresh_policy_claims(doc.policy)
	from insure_core.utils import notify

	notify.claim_received(doc)


def pick_adjuster() -> str | None:
	"""The active claims adjuster with the fewest open claims; else the default adjuster."""
	users = frappe.get_all(
		"Has Role",
		filters={"role": ADJUSTER, "parenttype": "User"},
		pluck="parent",
		distinct=True,
	)
	users = [
		u for u in users if u not in ("Administrator", "Guest") and frappe.db.get_value("User", u, "enabled")
	]
	if not users:
		return setting("default_adjuster")
	load = dict(
		frappe.db.sql(
			"""select adjuster, count(*) from `tabInsure Claim` where status in %s group by adjuster""",
			(OPEN,),
		)
	)
	return min(users, key=lambda u: (load.get(u, 0), u))


def assign(doc, user: str) -> None:
	from frappe.desk.form import assign_to

	add = getattr(assign_to, "_add", None) or assign_to.add
	try:
		add(
			{
				"assign_to": [user],
				"doctype": doc.doctype,
				"name": doc.name,
				"description": _("New claim {0}").format(doc.name),
			}
		)
	except frappe.DuplicateEntryError:
		pass
	except Exception:
		frappe.log_error(title=_("Could not assign claim {0}").format(doc.name))


# ---------------------------------------------------------------- actions
def _policy_and_cov(doc):
	policy = frappe.get_doc("Insure Policy", doc.policy)
	return policy, next(c for c in policy.coverages if c.coverage_code == doc.coverage_code)


def act(doc, action: str, reason: str | None = None, amount=None, notes: str | None = None) -> str:
	"""Move a claim along. Returns the new status."""
	require(ADJUSTER, MANAGER)
	status = doc.status
	if action == "start":
		_expect(status, "Reported")
		doc.status = "Under Assessment"
	elif action == "assess":
		_expect(status, "Under Assessment")
		if not doc.items:
			frappe.throw(_("Add the assessment lines first."))
		policy, cov = _policy_and_cov(doc)
		run_checks(doc, policy)
		if doc.flags.cover_problems:
			frappe.throw(
				_("The loss is not covered: {0}. Reject the claim.").format(
					"; ".join(_(p) for p in doc.flags.cover_problems)
				)
			)
		assess(doc, policy, cov)
		if flt(doc.approved_amount) <= 0:
			frappe.throw(_("Nothing is payable after the deductible: reject the claim instead."))
		limit = setting_float("adjuster_approval_limit")
		over_limit = bool(limit) and flt(doc.approved_amount) > limit
		unreviewed = bool(doc.needs_review) and not doc.reviewed
		if (over_limit or unreviewed) and not is_manager():
			doc.status = "Pending Approval"
		else:
			_approve(doc)
		set_reserve(doc, flt(doc.approved_amount) - flt(doc.paid_amount), "Assessment", notes)
	elif action == "approve":
		_expect(status, "Pending Approval")
		if not is_manager():
			frappe.throw(
				_("An Insure Manager approves claims above the adjuster limit."), frappe.PermissionError
			)
		if doc.needs_review and not doc.reviewed:
			frappe.throw(_("Tick Review Done after looking at the fraud flags."))
		_approve(doc)
	elif action == "reject":
		_expect(status, "Reported", "Under Assessment", "Pending Approval", "Approved")
		if flt(doc.paid_amount):
			frappe.throw(_("Part of the claim was paid: settle or close it instead."))
		if not (reason or "").strip():
			frappe.throw(_("Give the reason for the rejection; it is sent to the policyholder."))
		doc.rejection_reason = reason
		doc.status = "Rejected"
		set_reserve(doc, 0, "Closure", reason)
	elif action == "withdraw":
		_expect(status, "Reported", "Under Assessment", "Pending Approval", "Approved")
		if flt(doc.paid_amount):
			frappe.throw(_("Part of the claim was paid."))
		doc.status = "Withdrawn"
		set_reserve(doc, 0, "Closure", reason)
	elif action == "close":
		_expect(status, "Settled", "Rejected", "Withdrawn", "Partly Paid")
		if status == "Partly Paid":
			set_reserve(doc, 0, "Closure", notes or _("Closed without further payment"))
		doc.status = "Closed"
	elif action == "reopen":
		_expect(status, "Closed", "Rejected", "Settled")
		if not is_manager():
			frappe.throw(_("Only an Insure Manager reopens claims."), frappe.PermissionError)
		doc.status = "Under Assessment"
		doc.approved_by, doc.approved_on = None, None
		set_reserve(doc, max(flt(doc.claimed_amount) - flt(doc.paid_amount), 0), "Reopened", notes)
	elif action == "reserve":
		_expect(status, *OPEN)
		set_reserve(doc, amount, "Adjustment", notes)
	else:
		frappe.throw(_("Unknown action {0}.").format(action))
	if notes:
		doc.decision_notes = "\n".join(filter(None, [doc.decision_notes, notes]))
	doc.flags.ignore_permissions = True
	doc.save()
	if doc.status != status:
		doc.add_comment("Info", _("{0} → {1}").format(_(status), _(doc.status)))
		from insure_core.utils import notify

		notify.claim_status_changed(doc, status)
	refresh_policy_claims(doc.policy)
	return doc.status


def _expect(status, *allowed):
	if status not in allowed:
		frappe.throw(_("A {0} claim cannot do that.").format(_(status)))


def _approve(doc) -> None:
	doc.status = "Approved"
	doc.approved_by = frappe.session.user
	doc.approved_on = now_datetime()


# ---------------------------------------------------------------- payments and recoveries
def validate_payment(doc) -> None:
	claim = frappe.get_doc("Insure Claim", doc.claim)
	if claim.status not in ("Approved", "Partly Paid"):
		frappe.throw(
			_("Claim {0} is {1}: only an approved claim is paid.").format(claim.name, _(claim.status))
		)
	if claim.needs_review and not claim.reviewed:
		frappe.throw(_("Claim {0} is flagged for review: tick Review Done first.").format(claim.name))
	left = calc.money(flt(claim.approved_amount) - flt(claim.paid_amount))
	if flt(doc.amount) <= 0 or flt(doc.amount) > left + calc.EPS:
		frappe.throw(
			_("Pay between 0 and the {0} left on the claim.").format(frappe.format(left, "Currency"))
		)
	if doc.payee_type == "Policyholder" and not doc.payee_name:
		doc.payee_name = claim.holder_name


def on_payment(doc, cancel: bool = False) -> None:
	claim = frappe.get_doc("Insure Claim", doc.claim)
	if cancel and claim.status == "Closed":
		frappe.throw(_("Reopen claim {0} first.").format(claim.name))
	paid = frappe.db.sql(
		"select coalesce(sum(amount), 0) from `tabInsure Claim Payment` where claim = %s and docstatus = 1",
		claim.name,
	)[0][0]
	claim.paid_amount = calc.money(paid)
	left = calc.money(flt(claim.approved_amount) - claim.paid_amount)
	before = claim.status
	if cancel:
		claim.status = "Partly Paid" if claim.paid_amount else "Approved"
		set_reserve(claim, left, "Payment", _("Payment {0} cancelled").format(doc.name))
	elif doc.payment_type == "Final" or left <= calc.EPS:
		claim.status = "Settled"
		set_reserve(claim, 0, "Payment", _("Final payment {0}").format(doc.name))
	else:
		claim.status = "Partly Paid"
		set_reserve(claim, left, "Payment", _("Payment {0}").format(doc.name))
	claim.db_set({"paid_amount": claim.paid_amount, "status": claim.status})
	_coverage_paid(claim)
	refresh_policy_claims(claim.policy)
	if claim.status != before:
		from insure_core.utils import notify

		notify.claim_status_changed(claim, before)


def _coverage_paid(claim) -> None:
	paid = frappe.db.sql(
		"""select coalesce(sum(paid_amount), 0) from `tabInsure Claim` where policy = %s and coverage_code = %s""",
		(claim.policy, claim.coverage_code),
	)[0][0]
	row = frappe.db.get_value(
		"Insure Policy Coverage", {"parent": claim.policy, "coverage_code": claim.coverage_code}, "name"
	)
	if row:
		frappe.db.set_value("Insure Policy Coverage", row, "paid_claims", flt(paid), update_modified=False)


def validate_recovery(doc) -> None:
	claim = frappe.db.get_value("Insure Claim", doc.claim, ["paid_amount", "recovered_amount"], as_dict=True)
	if not flt(claim.paid_amount):
		frappe.throw(_("Nothing was paid on claim {0} yet.").format(doc.claim))
	if flt(doc.amount) <= 0:
		frappe.throw(_("Enter the amount recovered."))


def on_recovery(doc) -> None:
	claim = frappe.get_doc("Insure Claim", doc.claim)
	recovered = frappe.db.sql(
		"select coalesce(sum(amount), 0) from `tabInsure Claim Recovery` where claim = %s and docstatus = 1",
		claim.name,
	)[0][0]
	claim.recovered_amount = calc.money(recovered)
	claim.db_set("recovered_amount", claim.recovered_amount, update_modified=False)
	set_reserve(claim, claim.reserve_amount, "Recovery")
	refresh_policy_claims(claim.policy)


# ---------------------------------------------------------------- policy figures
def refresh_policy_claims(policy: str) -> None:
	"""Claims count, paid and the loss ratio (incurred over premium earned so far) of a policy."""
	count, paid, incurred = frappe.db.sql(
		"""select count(*), coalesce(sum(paid_amount - recovered_amount), 0), coalesce(sum(incurred_amount), 0)
		from `tabInsure Claim` where policy = %s and status != 'Withdrawn'""",
		policy,
	)[0]
	p = frappe.db.get_value(
		"Insure Policy", policy, ["net_premium", "start_date", "end_date", "policyholder"], as_dict=True
	)
	upto = min(getdate(nowdate()), getdate(p.end_date))
	earned = flt(p.net_premium) * calc.earned_share(p.start_date, p.end_date, p.start_date, upto)
	frappe.db.set_value(
		"Insure Policy",
		policy,
		{
			"claims_count": cint(count),
			"claims_paid": calc.money(paid),
			"loss_ratio": calc.loss_ratio(incurred, earned) or 0,
		},
		update_modified=False,
	)
	holder_count, holder_paid = frappe.db.sql(
		"""select count(*), coalesce(sum(paid_amount), 0) from `tabInsure Claim`
		where policyholder = %s and status != 'Withdrawn'""",
		p.policyholder,
	)[0]
	frappe.db.set_value(
		"Insure Policyholder",
		p.policyholder,
		{"claims_count": cint(holder_count), "claims_paid": flt(holder_paid)},
		update_modified=False,
	)


def can_act(user=None) -> bool:
	return has_any(ADJUSTER, MANAGER, user=user)
