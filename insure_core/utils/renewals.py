"""Renewals: a renewal quote for every policy about to expire.

The renewal is quoted on the expiring policy's cover with what its claims history earned: one more
claim-free year (a step up the no-claim discount scale) or steps back per claim, and the product's
loading per claim. A renewal is referred to an underwriter when the expiring loss ratio is above the
product's limit. Claim-free renewals can be quoted straight away (InsureCore Settings).
"""

import frappe
from frappe import _
from frappe.utils import add_days, add_years, cint, flt, getdate, nowdate

from insure_core.utils import calculations as calc
from insure_core.utils import underwriting
from insure_core.utils.settings import setting_int

LIVE_QUOTES = ("Draft", "Referred", "Quoted", "Accepted", "Converted")


def claims_in_term(policy) -> int:
	return frappe.db.count(
		"Insure Claim",
		{
			"policy": policy.name,
			"status": ("not in", ("Withdrawn", "Rejected")),
			"loss_date": ("between", (policy.start_date, policy.end_date)),
		},
	)


def prior_claims(policyholder: str, start) -> int:
	return frappe.db.count(
		"Insure Claim",
		{
			"policyholder": policyholder,
			"status": ("not in", ("Withdrawn", "Rejected")),
			"loss_date": (">=", add_years(start, -3)),
		},
	)


def renewal_quote_of(policy: str) -> str | None:
	return frappe.db.get_value("Insure Quote", {"renewal_of": policy, "status": ("in", LIVE_QUOTES)}, "name")


def make_renewal_quote(policy) -> str | None:
	doc = frappe.get_doc("Insure Policy", policy) if isinstance(policy, str) else policy
	existing = renewal_quote_of(doc.name)
	if existing:
		return existing
	product = underwriting.product_doc(doc.product)
	if not product.is_active:
		doc.add_comment(
			"Info", _("Not renewed automatically: product {0} is no longer sold.").format(doc.product)
		)
		return None
	claims = claims_in_term(doc)
	terms = calc.renewal_adjustments(
		claims,
		doc.claim_free_years,
		product.ncd_step_back,
		product.claim_loading_percent,
		flt(doc.loss_ratio),
		product.max_loss_ratio_percent,
	)
	start = add_days(doc.end_date, 1)
	plan = (
		doc.instalment_plan
		if doc.instalment_plan
		and frappe.db.get_value("Insure Instalment Plan", doc.instalment_plan, "is_active")
		else None
	)
	quote = frappe.new_doc("Insure Quote")
	quote.update(
		{
			"policyholder": doc.policyholder,
			"product": doc.product,
			"agent": doc.agent
			if doc.agent and frappe.db.get_value("Insure Agent", doc.agent, "is_active")
			else None,
			"quote_date": nowdate(),
			"start_date": start,
			"sum_insured": doc.sum_insured,
			"rating_zone": doc.rating_zone,
			"prior_claims": prior_claims(doc.policyholder, start),
			"claim_free_years": terms["claim_free_years"],
			"underwriter_loading_percent": terms["loading_percent"],
			"instalment_plan": plan,
			"special_conditions": doc.special_conditions,
			"renewal_of": doc.name,
			"decision_notes": "\n".join(terms["notes"]),
		}
	)
	for row in doc.risk_items:
		quote.append(
			"risk_items",
			{
				k: row.get(k)
				for k in ("item_type", "description", "identifier", "year_made", "value", "details")
			},
		)
	for row in doc.coverages:
		quote.append(
			"coverages", {"coverage_code": row.coverage_code, "selected": 1, "limit_amount": row.limit_amount}
		)
	codes = {r.coverage_code for r in doc.coverages}
	underwriting.fill_coverages(quote, product)
	for row in quote.coverages:
		if row.coverage_code not in codes and not row.is_mandatory:
			row.selected = 0
	quote.flags.ignore_permissions = True
	quote.insert()
	if terms["refer"]:
		underwriting.issue(quote)  # the loss ratio refers it
	elif not claims and cint(
		frappe.db.get_single_value("InsureCore Settings", "auto_approve_clean_renewals")
	):
		quote.db_set({"status": "Quoted", "valid_till": doc.end_date})
	else:
		underwriting.issue(quote)
	doc.add_comment("Info", _("Renewal quote {0}").format(quote.name))
	from insure_core.utils import notify

	notify.renewal_quoted(quote)
	return quote.name


def due_for_renewal(today=None) -> list[str]:
	today = getdate(today or nowdate())
	horizon = add_days(today, setting_int("renewal_notice_days", 30))
	names = frappe.get_all(
		"Insure Policy",
		filters={
			"docstatus": 1,
			"status": ("in", ("Active", "In Grace")),
			"end_date": ("between", (today, horizon)),
			"renewed_by": ("is", "not set"),
		},
		pluck="name",
	)
	return [n for n in names if not renewal_quote_of(n)]
