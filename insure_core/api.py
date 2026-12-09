"""Whitelisted endpoints of the desk screens. Each checks the document permission it acts on."""

import frappe
from frappe import _

from insure_core.utils import billing, claims, parties, policies, renewals, reports, underwriting
from insure_core.utils.roles import AGENT, STAFF, require


def _doc(doctype: str, name: str, ptype: str = "write"):
	doc = frappe.get_doc(doctype, name)
	doc.check_permission(ptype)
	return doc


# ---------------------------------------------------------------- parties
@frappe.whitelist()
def invite_policyholder(policyholder: str) -> str:
	return parties.ensure_portal_user(_doc("Insure Policyholder", policyholder))


# ---------------------------------------------------------------- quotes
@frappe.whitelist()
def issue_quote(quote: str) -> str:
	return underwriting.issue(_doc("Insure Quote", quote))


@frappe.whitelist()
def accept_quote(quote: str) -> None:
	underwriting.accept(_doc("Insure Quote", quote))


@frappe.whitelist()
def decline_quote(quote: str, reason: str | None = None) -> None:
	underwriting.decline(_doc("Insure Quote", quote), reason)


@frappe.whitelist()
def decide_referral(
	referral: str, decision: str, loading: float = 0, conditions: str | None = None, notes: str | None = None
) -> str:
	doc = _doc("Insure Referral", referral)
	return underwriting.decide_referral(doc, decision, loading, conditions, notes).status


@frappe.whitelist()
def make_policy(quote: str) -> str:
	return policies.make_policy(_doc("Insure Quote", quote))


# ---------------------------------------------------------------- policies
@frappe.whitelist()
def refresh_policy(policy: str) -> str:
	return policies.refresh(_doc("Insure Policy", policy, "read"))


@frappe.whitelist()
def renew_policy(policy: str) -> str | None:
	doc = _doc("Insure Policy", policy, "read")
	frappe.get_doc({"doctype": "Insure Quote"}).check_permission("create")
	return renewals.make_renewal_quote(doc)


# ---------------------------------------------------------------- billing
@frappe.whitelist()
def outstanding_invoices(policyholder: str) -> list[dict]:
	frappe.get_doc("Insure Policyholder", policyholder).check_permission("read")
	return frappe.get_all(
		"Insure Premium Invoice",
		filters={"policyholder": policyholder, "docstatus": 1, "outstanding_amount": (">", 0)},
		fields=["name", "policy", "due_date", "outstanding_amount"],
		order_by="due_date asc",
	)


@frappe.whitelist()
def mark_refunded(invoice: str, refunded_on: str | None = None, reference: str | None = None) -> None:
	billing.mark_refunded(_doc("Insure Premium Invoice", invoice, "submit"), refunded_on, reference)


@frappe.whitelist()
def mark_statement_paid(statement: str, paid_on: str | None = None, reference: str | None = None) -> None:
	billing.mark_statement_paid(_doc("Insure Commission Statement", statement, "submit"), paid_on, reference)


# ---------------------------------------------------------------- claims
@frappe.whitelist()
def claim_action(
	claim: str, action: str, reason: str | None = None, amount: float | None = None, notes: str | None = None
) -> str:
	return claims.act(_doc("Insure Claim", claim), action, reason, amount, notes)


# ---------------------------------------------------------------- pages
@frappe.whitelist()
def quick_quote(
	product: str,
	sum_insured: float,
	start_date: str | None = None,
	insured_age=None,
	risk_year=None,
	zone: str | None = None,
	prior_claims=0,
	claim_free_years=0,
	instalment_plan: str | None = None,
	coverages=None,
) -> dict:
	require(*STAFF, AGENT)
	if isinstance(coverages, str):
		coverages = frappe.parse_json(coverages)
	return underwriting.quick_price(
		product,
		sum_insured,
		start_date,
		insured_age,
		risk_year,
		zone,
		prior_claims,
		claim_free_years,
		instalment_plan,
		coverages,
	)


@frappe.whitelist()
def cockpit() -> dict:
	require(*STAFF)
	from frappe.utils import add_days, add_months, get_first_day, nowdate

	today = nowdate()
	months = []
	for i in range(11, -1, -1):
		start = get_first_day(add_months(today, -i))
		end = add_days(add_months(start, 1), -1)
		written = frappe.db.sql(
			"""select coalesce(sum(net_premium), 0) from `tabInsure Premium Invoice`
			where docstatus = 1 and posting_date between %s and %s""",
			(start, end),
		)[0][0]
		incurred = frappe.db.sql(
			"""select coalesce(sum(incurred_amount), 0) from `tabInsure Claim`
			where status != 'Withdrawn' and loss_date between %s and %s""",
			(start, end),
		)[0][0]
		months.append({"label": start.strftime("%b %y"), "written": written, "incurred": incurred})
	by_line = frappe.db.sql(
		"""select line, count(*) as policies, coalesce(sum(net_premium), 0) as premium from `tabInsure Policy`
		where docstatus = 1 and status in ('Active', 'In Grace') group by line order by premium desc""",
		as_dict=True,
	)
	return {
		"kpis": reports.kpis(),
		"months": months,
		"by_line": by_line,
		"referrals": frappe.get_all(
			"Insure Referral",
			filters={"status": "Open"},
			fields=["name", "quote", "holder_name", "product", "sum_insured", "creation"],
			order_by="creation asc",
			limit=8,
		),
		"review": frappe.get_all(
			"Insure Claim",
			filters={
				"needs_review": 1,
				"reviewed": 0,
				"status": ("not in", ("Rejected", "Withdrawn", "Closed")),
			},
			fields=["name", "holder_name", "claimed_amount", "fraud_score", "status"],
			order_by="fraud_score desc",
			limit=8,
		),
		"overdue": frappe.get_all(
			"Insure Premium Invoice",
			filters={"docstatus": 1, "outstanding_amount": (">", 0), "due_date": ("<", today)},
			fields=["name", "policy", "holder_name", "due_date", "outstanding_amount"],
			order_by="due_date asc",
			limit=8,
		),
		"renewals": frappe.get_all(
			"Insure Policy",
			filters={
				"docstatus": 1,
				"status": ("in", ("Active", "In Grace")),
				"end_date": ("between", (today, add_days(today, 30))),
				"renewed_by": ("is", "not set"),
			},
			fields=["name", "holder_name", "product", "end_date", "net_premium"],
			order_by="end_date asc",
			limit=8,
		),
	}


@frappe.whitelist()
def claims_board(only_mine: int = 0) -> list[dict]:
	filters = {
		"status": ("in", ("Reported", "Under Assessment", "Pending Approval", "Approved", "Partly Paid"))
	}
	if int(only_mine or 0):
		filters["adjuster"] = frappe.session.user
	return frappe.get_list(
		"Insure Claim",
		filters=filters,
		fields=[
			"name",
			"status",
			"holder_name",
			"policy",
			"coverage_name",
			"loss_date",
			"claimed_amount",
			"approved_amount",
			"paid_amount",
			"reserve_amount",
			"fraud_score",
			"needs_review",
			"reviewed",
			"decision_due",
			"adjuster",
		],
		order_by="reported_on asc",
		limit_page_length=500,
	)


# ---------------------------------------------------------------- demo
@frappe.whitelist(methods=["POST"])
def load_demo() -> dict:
	"""Sample products, policyholders, policies and claims made through the real flows."""
	from insure_core.utils import demo
	from insure_core.utils.roles import MANAGER

	require(MANAGER)
	return demo.load()
