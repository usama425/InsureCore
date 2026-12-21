"""Policies: issue from an accepted quote, the instalment schedule, and the policy status.

A policy is made from an accepted quote and copies its price: the premium cannot be edited on the
policy. Submitting it issues it: the instalment schedule is built from the gross premium and the
instalment plan, and a verification code is printed on the certificate. The status then follows the
money every night: Active, In Grace while an instalment is overdue by up to the grace period, Lapsed
after that (reinstated by paying within the reinstatement window), and Expired or Renewed after the
end date. Cancellation goes through a Cancellation endorsement.
"""

import frappe
from frappe import _
from frappe.utils import add_days, cint, date_diff, flt, getdate, nowdate
from frappe.utils.password import get_encryption_key

from insure_core.utils import calculations as calc
from insure_core.utils import notify
from insure_core.utils.parties import check_agent, check_insurable
from insure_core.utils.settings import setting_int
from insure_core.utils.underwriting import instalment_terms

FINAL = ("Cancelled",)
IN_FORCE = ("Active", "In Grace")
QUOTE_FIELDS = (
	"policyholder",
	"product",
	"agent",
	"start_date",
	"end_date",
	"sum_insured",
	"rating_zone",
	"claim_free_years",
	"ncd_percent",
	"special_conditions",
	"instalment_plan",
	"net_premium",
	"policy_fee",
	"premium_tax",
	"gross_premium",
	"renewal_of",
)


# ---------------------------------------------------------------- from the quote
def make_policy(quote) -> str:
	"""An accepted quote → a draft policy for the underwriter to check and submit."""
	if quote.status != "Accepted":
		frappe.throw(_("Accept the quote first."))
	if quote.policy and frappe.db.exists("Insure Policy", {"name": quote.policy, "docstatus": ("<", 2)}):
		return quote.policy
	policy = frappe.new_doc("Insure Policy")
	policy.quote = quote.name
	sync_from_quote(policy, quote)
	policy.insert()
	quote.db_set({"status": "Converted", "policy": policy.name})
	return policy.name


def sync_from_quote(policy, quote=None) -> None:
	"""The price and cover of a draft policy always come from its quote."""
	quote = quote or frappe.get_doc("Insure Quote", policy.quote)
	for field in QUOTE_FIELDS:
		policy.set(field, quote.get(field))
	policy.is_renewal = 1 if quote.renewal_of else 0
	policy.set(
		"coverages",
		[
			{
				"coverage_code": r.coverage_code,
				"coverage_name": r.coverage_name,
				"limit_amount": r.limit_amount,
				"deductible": r.deductible,
				"deductible_percent": r.deductible_percent,
				"co_insurance_percent": r.co_insurance_percent,
				"premium": r.premium,
			}
			for r in quote.coverages
			if cint(r.selected)
		],
	)
	if not policy.risk_items:
		policy.set(
			"risk_items",
			[
				{
					k: r.get(k)
					for k in ("item_type", "description", "identifier", "year_made", "value", "details")
				}
				for r in quote.risk_items
			],
		)


def validate_policy(doc) -> None:
	if not doc.quote:
		frappe.throw(_("Make a policy from an accepted quote."))
	if doc.docstatus == 0:
		quote = frappe.get_doc("Insure Quote", doc.quote)
		if (
			quote.policy
			and quote.policy != doc.name
			and frappe.db.exists("Insure Policy", {"name": quote.policy, "docstatus": ("<", 2)})
		):
			frappe.throw(_("Quote {0} already became policy {1}.").format(doc.quote, quote.policy))
		sync_from_quote(doc, quote)
		doc.status = "Draft"
	if getdate(doc.end_date) < getdate(doc.start_date):
		frappe.throw(_("The policy ends before it starts."))
	problem = calc.shares_problem([b.share_percent for b in doc.beneficiaries])
	if problem:
		frappe.throw(_(problem))


def before_submit(doc) -> None:
	check_insurable(doc.policyholder)
	check_agent(doc.agent, doc.start_date)
	quote_status = frappe.db.get_value("Insure Quote", doc.quote, "status")
	if quote_status not in ("Accepted", "Converted"):
		frappe.throw(_("Quote {0} is {1}.").format(doc.quote, _(quote_status)))
	backdated = getdate(doc.start_date) < getdate(add_days(nowdate(), -setting_int("grace_days", 30)))
	if backdated and not frappe.flags.in_insure_demo:
		frappe.throw(_("A policy cannot start more than the grace period in the past."))
	doc.issue_date = nowdate()
	doc.verification_code = calc.verification_code(doc.name, get_encryption_key())
	_loading, count, frequency, deposit = instalment_terms(doc.instalment_plan)
	schedule = calc.instalment_schedule(doc.start_date, doc.gross_premium, count, frequency, deposit)
	if schedule[-1]["due_date"] > getdate(doc.end_date):
		frappe.throw(_("The last instalment falls after the end of the policy: choose a shorter plan."))
	doc.set("instalments", [{**row, "status": "Not Invoiced"} for row in schedule])
	set_money(doc)
	doc.status = status_of(doc)


def on_submit(doc) -> None:
	from insure_core.utils import billing

	frappe.db.set_value("Insure Quote", doc.quote, {"status": "Converted", "policy": doc.name})
	if doc.renewal_of:
		frappe.db.set_value("Insure Policy", doc.renewal_of, "renewed_by", doc.name)
	billing.invoice_due_instalments(doc)
	billing.refresh_policyholder(doc.policyholder)
	notify.policy_issued(doc)


def before_cancel(doc) -> None:
	if frappe.db.exists("Insure Premium Invoice", {"policy": doc.name, "docstatus": 1}):
		frappe.throw(_("Premium has been invoiced: cancel the policy with a Cancellation endorsement."))
	if frappe.db.exists("Insure Claim", {"policy": doc.name}):
		frappe.throw(_("The policy has claims: cancel it with a Cancellation endorsement."))


def on_cancel(doc) -> None:
	doc.db_set("status", "Cancelled")
	frappe.db.set_value("Insure Quote", doc.quote, {"status": "Accepted", "policy": None})
	if doc.renewal_of:
		frappe.db.set_value("Insure Policy", doc.renewal_of, "renewed_by", None)


# ---------------------------------------------------------------- money and status
def set_money(doc) -> None:
	"""Billed, paid, outstanding, paid-to and next due from the instalment rows."""
	rows = [r for r in doc.instalments if r.status != "Cancelled"]
	billed = sum(flt(r.amount) for r in rows if r.invoice)
	paid = sum(flt(r.paid_amount) for r in rows)
	doc.billed_amount = calc.money(billed)
	doc.paid_amount = calc.money(paid)
	doc.outstanding_amount = calc.money(billed - paid)
	doc.paid_to_date = calc.paid_to_date(doc.end_date, [r.as_dict() for r in rows]) if rows else doc.end_date
	unpaid = [getdate(r.due_date) for r in rows if flt(r.paid_amount) + calc.EPS < flt(r.amount)]
	doc.next_due_date = min(unpaid) if unpaid else None


def status_of(doc, today=None) -> str:
	if doc.status in FINAL:
		return doc.status
	today = getdate(today or nowdate())
	rows = [r.as_dict() for r in doc.instalments if r.status != "Cancelled"]
	status, _oldest = calc.policy_state(
		today, doc.start_date, doc.end_date, rows, setting_int("grace_days", 30)
	)
	if status == "Expired" and doc.renewed_by:
		return "Renewed"
	if doc.status == "Lapsed" and doc.lapsed_on and status != "Lapsed":
		# paid up again: back in force only inside the reinstatement window
		if date_diff(today, doc.lapsed_on) > setting_int("reinstatement_days", 90):
			return "Lapsed"
	return status


def refresh(policy, today=None) -> str:
	"""Recompute the money fields and status of a submitted policy and store them."""
	doc = frappe.get_doc("Insure Policy", policy) if isinstance(policy, str) else policy
	if doc.docstatus != 1:
		return doc.status
	set_money(doc)
	status = status_of(doc, today)
	values = {
		"billed_amount": doc.billed_amount,
		"paid_amount": doc.paid_amount,
		"outstanding_amount": doc.outstanding_amount,
		"paid_to_date": doc.paid_to_date,
		"next_due_date": doc.next_due_date,
		"status": status,
	}
	if status == "Lapsed" and doc.status != "Lapsed":
		values["lapsed_on"] = getdate(today or nowdate())
	elif status in IN_FORCE and doc.lapsed_on:
		values["lapsed_on"] = None
	before = doc.status
	if status != before:
		doc.add_comment("Info", _("Status: {0} → {1}").format(_(before), _(status)))
	frappe.db.set_value("Insure Policy", doc.name, values, update_modified=False)
	doc.update(values)
	if status != before:
		notify.policy_status_changed(doc, before)
	return status


def refresh_all(today=None) -> dict:
	counts = {}
	day = getdate(today or nowdate())
	for name, stored_status, end_date in frappe.get_all(
		"Insure Policy",
		filters={"docstatus": 1, "status": ("not in", ("Cancelled", "Expired", "Renewed"))},
		fields=["name", "status", "end_date"],
		as_list=True,
	):
		if stored_status == "Lapsed" and getdate(end_date) < day:
			continue  # lapsed for good
		status = refresh(name, today)
		counts[status] = counts.get(status, 0) + 1
	return counts


def in_force_on(policy, day) -> bool:
	return policy.docstatus == 1 and getdate(policy.start_date) <= getdate(day) <= getdate(policy.end_date)
