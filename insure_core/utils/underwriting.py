"""Quotes: filling coverages from the product, rating, referral to an underwriter and the quote's life.

A quote is priced on every save while it is open (Draft, Referred or Quoted). Issuing it either makes
it Quoted (valid for the settings' number of days) or, when the risk is outside what the product
accepts automatically, Referred with an Insure Referral for the underwriters. An approved referral can
add a loading and special conditions; the quote is then Quoted. An accepted quote becomes a policy.
"""

import frappe
from frappe import _
from frappe.utils import add_days, cint, flt, getdate, now_datetime, nowdate

from insure_core.utils import calculations as calc
from insure_core.utils import notify
from insure_core.utils.parties import check_agent, check_insurable
from insure_core.utils.roles import MANAGER, UNDERWRITER, has_any, require
from insure_core.utils.settings import setting_float, setting_int

OPEN = ("Draft", "Referred", "Quoted")
# changing these on a Quoted or Referred quote sends it back to Draft
PRICED_FIELDS = (
	"product",
	"sum_insured",
	"start_date",
	"rating_zone",
	"prior_claims",
	"claim_free_years",
	"instalment_plan",
)


def product_doc(product: str):
	return frappe.get_cached_doc("Insure Product", product)


def fill_coverages(quote, product) -> None:
	"""Copy the product's coverages; keep the selection of rows that are already there."""
	selected = {row.coverage_code: cint(row.selected) for row in quote.coverages}
	limits = {row.coverage_code: flt(row.limit_amount) for row in quote.coverages}
	quote.set("coverages", [])
	for cov in product.coverages:
		limit = limits.get(cov.coverage_code) or calc.coverage_limit(cov.as_dict(), quote.sum_insured)
		quote.append(
			"coverages",
			{
				"selected": 1 if cov.is_mandatory else selected.get(cov.coverage_code, 1),
				"coverage_code": cov.coverage_code,
				"coverage_name": cov.coverage_name,
				"is_mandatory": cov.is_mandatory,
				"rate_type": cov.rate_type,
				"rate": cov.rate,
				"limit_amount": limit,
				"deductible": cov.deductible,
				"deductible_percent": cov.deductible_percent,
				"co_insurance_percent": cov.co_insurance_percent,
			},
		)


def rating_values(doc) -> dict:
	"""The values the product's rating factors look at."""
	insured_age = None
	if doc.policyholder:
		birth = frappe.db.get_value("Insure Policyholder", doc.policyholder, "date_of_birth")
		insured_age = calc.age_on(birth, doc.start_date) if birth else None
	years = [cint(r.year_made) for r in doc.risk_items if cint(r.year_made)]
	risk_age = max(getdate(doc.start_date).year - min(years), 0) if years and doc.start_date else None
	return {
		"Insured Age": insured_age,
		"Risk Age": risk_age,
		"Sum Insured": flt(doc.sum_insured),
		"Prior Claims": cint(doc.prior_claims),
		"Zone": doc.rating_zone,
	}


def instalment_terms(plan: str | None) -> tuple[float, int, str, float]:
	"""(loading %, instalments, frequency, first instalment %) of a plan, or one payment."""
	if not plan:
		return 0.0, 1, "Monthly", 0.0
	p = frappe.get_cached_doc("Insure Instalment Plan", plan)
	return flt(p.loading_percent), cint(p.instalments), p.frequency, flt(p.deposit_percent)


def price(doc) -> dict:
	"""Rate a quote (or anything with the same fields) and write the premium onto it."""
	product = product_doc(doc.product)
	values = rating_values(doc)
	ncd = calc.ncd_percent(product.ncd_scale, doc.claim_free_years)
	loading, *_rest = instalment_terms(doc.instalment_plan)
	result = calc.rate_quote(
		[
			{
				"coverage_code": r.coverage_code,
				"selected": cint(r.selected),
				"rate_type": r.rate_type,
				"rate": r.rate,
				"limit": flt(r.limit_amount),
			}
			for r in doc.coverages
		],
		doc.sum_insured,
		[f.as_dict() for f in product.rating_factors],
		values,
		ncd_pct=ncd,
		uw_loading_pct=flt(doc.underwriter_loading_percent),
		instalment_loading_pct=loading,
		min_premium=product.min_premium,
		policy_fee=setting_float("policy_fee"),
		tax_pct=setting_float("premium_tax_percent"),
		term_months=product.term_months,
	)
	premiums = {r["coverage_code"]: r["premium"] for r in result["coverages"]}
	for row in doc.coverages:
		row.premium = premiums.get(row.coverage_code, 0) if cint(row.selected) else 0
	doc.update(
		{
			"insured_age": values["Insured Age"],
			"risk_age": values["Risk Age"],
			"base_premium": result["base_premium"],
			"factor_loading_percent": result["factor_percent"],
			"ncd_percent": result["ncd_percent"],
			"net_premium": result["net_premium"],
			"policy_fee": result["policy_fee"],
			"premium_tax": result["premium_tax"],
			"gross_premium": result["gross_premium"],
			"rating_notes": "\n".join(result["notes"]),
		}
	)
	return result


def referral_reasons(doc, result) -> list[str]:
	product = product_doc(doc.product)
	extra = []
	if doc.renewal_of and flt(product.max_loss_ratio_percent):
		ratio = flt(frappe.db.get_value("Insure Policy", doc.renewal_of, "loss_ratio"))
		if ratio > flt(product.max_loss_ratio_percent):
			extra.append(_("Loss ratio of the expiring policy is {0}%").format(flt(ratio, 1)))
	return calc.referral_reasons(
		doc.sum_insured, product.auto_accept_limit, product.max_sum_insured, result["referrals"], extra
	)


def approved_referral(doc) -> str | None:
	"""An approved referral of this quote that covered at least this sum insured."""
	for name, sum_insured in frappe.get_all(
		"Insure Referral",
		filters={"quote": doc.name, "status": "Approved"},
		fields=["name", "sum_insured"],
		as_list=True,
		order_by="creation desc",
	):
		if flt(sum_insured) + 0.005 >= flt(doc.sum_insured):
			return name
	return None


def validate_quote(doc) -> None:
	before = doc.get_doc_before_save()
	if before and before.status not in OPEN:
		changed = [
			f
			for f in (*PRICED_FIELDS, "policyholder", "underwriter_loading_percent")
			if doc.has_value_changed(f)
		]
		if changed:
			frappe.throw(_("A {0} quote cannot be changed. Copy it to quote again.").format(_(before.status)))
		return
	product = product_doc(doc.product)
	if not product.is_active:
		frappe.throw(_("Product {0} is not sold any more.").format(doc.product))
	check_insurable(doc.policyholder)
	check_agent(doc.agent, doc.quote_date)
	if flt(doc.sum_insured) <= 0:
		frappe.throw(_("Enter the sum insured."))
	if doc.instalment_plan:
		if not product.allow_installments:
			frappe.throw(_("{0} is paid in one premium.").format(doc.product))
		if not frappe.db.get_value("Insure Instalment Plan", doc.instalment_plan, "is_active"):
			frappe.throw(_("Instalment plan {0} is not offered any more.").format(doc.instalment_plan))
	doc.end_date = calc.term_end(doc.start_date, product.term_months)
	if not doc.coverages or (before and before.product != doc.product):
		fill_coverages(doc, product)
	elif before and flt(before.sum_insured) != flt(doc.sum_insured):
		# limits set as a share of the sum insured follow it
		offered = {c.coverage_code: c for c in product.coverages}
		for row in doc.coverages:
			cov = offered.get(row.coverage_code)
			if cov and not flt(cov.limit_amount):
				row.limit_amount = calc.coverage_limit(cov.as_dict(), doc.sum_insured)
	codes = {c.coverage_code for c in product.coverages}
	for row in doc.coverages:
		if row.coverage_code not in codes:
			frappe.throw(
				_("Row {0}: {1} is not a coverage of {2}.").format(row.idx, row.coverage_code, doc.product)
			)
		if row.is_mandatory and not cint(row.selected):
			frappe.throw(_("{0} is mandatory.").format(row.coverage_name))
		if flt(row.limit_amount) <= 0 and cint(row.selected):
			frappe.throw(_("Row {0}: give {1} a limit.").format(row.idx, row.coverage_name))
	if not any(cint(r.selected) for r in doc.coverages):
		frappe.throw(_("Choose at least one coverage."))
	if flt(doc.underwriter_loading_percent) and doc.has_value_changed("underwriter_loading_percent"):
		if not has_any(UNDERWRITER, MANAGER):
			frappe.throw(_("Only underwriters change the underwriter loading."))
	if (
		before
		and before.status in ("Quoted", "Referred")
		and any(doc.has_value_changed(f) for f in PRICED_FIELDS)
	):
		doc.status = "Draft"
	price(doc)


def issue(doc) -> str:
	"""Draft → Quoted, or Referred with a referral when the risk needs an underwriter."""
	if doc.status != "Draft":
		frappe.throw(_("Only a draft quote can be issued."))
	if getdate(doc.start_date) < getdate(doc.quote_date):
		frappe.throw(_("Cover cannot start before the quote date."))
	result = price(doc)
	reasons = referral_reasons(doc, result)
	if reasons and not approved_referral(doc):
		doc.referral_reasons = "\n".join(reasons)
		doc.status = "Referred"
		doc.save()
		if not frappe.db.exists("Insure Referral", {"quote": doc.name, "status": "Open"}):
			frappe.get_doc(
				{"doctype": "Insure Referral", "quote": doc.name, "reasons": doc.referral_reasons}
			).insert(ignore_permissions=True)
		notify.quote_issued(doc)
		return doc.status
	doc.status = "Quoted"
	doc.valid_till = add_days(doc.quote_date, setting_int("quote_validity_days", 30))
	doc.save()
	notify.quote_issued(doc)
	return doc.status


def accept(doc) -> None:
	if doc.status != "Quoted":
		frappe.throw(_("Only a Quoted quote can be accepted."))
	if doc.valid_till and getdate(doc.valid_till) < getdate(nowdate()) and not frappe.flags.in_insure_demo:
		doc.db_set("status", "Expired")
		frappe.throw(_("This quote expired on {0}.").format(frappe.format(doc.valid_till, "Date")))
	doc.status = "Accepted"
	doc.save()


def decline(doc, reason: str | None = None) -> None:
	if doc.status not in (*OPEN, "Accepted"):
		frappe.throw(_("A {0} quote cannot be declined.").format(_(doc.status)))
	doc.status = "Declined"
	if reason:
		doc.decision_notes = reason
	doc.save()


def decide_referral(
	referral, decision: str, loading: float = 0, conditions: str | None = None, notes: str | None = None
):
	require(UNDERWRITER, MANAGER)
	if referral.status != "Open":
		frappe.throw(_("This referral was already decided."))
	if decision not in ("Approved", "Declined"):
		frappe.throw(_("Approve or decline."))
	referral.update(
		{
			"status": decision,
			"loading_percent": flt(loading),
			"special_conditions": conditions,
			"notes": notes,
			"underwriter": referral.underwriter or frappe.session.user,
			"decided_by": frappe.session.user,
			"decided_on": now_datetime(),
		}
	)
	referral.save(ignore_permissions=True)
	quote = frappe.get_doc("Insure Quote", referral.quote)
	if decision == "Declined":
		quote.flags.ignore_permissions = True
		decline(quote, notes or _("Declined by the underwriter"))
		return quote
	quote.underwriter_loading_percent = flt(quote.underwriter_loading_percent) + flt(loading)
	if conditions:
		quote.special_conditions = "\n".join(filter(None, [quote.special_conditions, conditions]))
	quote.decision_notes = notes or quote.decision_notes
	quote.status = "Draft"
	quote.flags.ignore_permissions = True
	quote.save()
	issue(quote)
	return quote


def expire_quotes() -> int:
	names = frappe.get_all(
		"Insure Quote", filters={"status": "Quoted", "valid_till": ("<", nowdate())}, pluck="name"
	)
	for name in names:
		frappe.db.set_value("Insure Quote", name, "status", "Expired")
	return len(names)


def quick_price(
	product: str,
	sum_insured,
	start_date=None,
	insured_age=None,
	risk_year=None,
	zone=None,
	prior_claims=0,
	claim_free_years=0,
	instalment_plan=None,
	coverages=None,
) -> dict:
	"""Price without a policyholder or a saved quote: the premium calculator and the website quote."""
	doc = product_doc(product)
	if not doc.is_active:
		frappe.throw(_("Product {0} is not sold any more.").format(product))
	start = getdate(start_date or nowdate())
	chosen = set(coverages or ())
	rows = []
	for cov in doc.coverages:
		selected = 1 if cov.is_mandatory or not chosen or cov.coverage_code in chosen else 0
		rows.append(
			{**cov.as_dict(), "selected": selected, "limit": calc.coverage_limit(cov.as_dict(), sum_insured)}
		)
	loading, *_rest = instalment_terms(instalment_plan if doc.allow_installments else None)
	values = {
		"Insured Age": cint(insured_age) if insured_age not in (None, "") else None,
		"Risk Age": max(start.year - cint(risk_year), 0) if cint(risk_year) else None,
		"Sum Insured": flt(sum_insured),
		"Prior Claims": cint(prior_claims),
		"Zone": zone,
	}
	result = calc.rate_quote(
		rows,
		sum_insured,
		[f.as_dict() for f in doc.rating_factors],
		values,
		ncd_pct=calc.ncd_percent(doc.ncd_scale, claim_free_years),
		instalment_loading_pct=loading,
		min_premium=doc.min_premium,
		policy_fee=setting_float("policy_fee"),
		tax_pct=setting_float("premium_tax_percent"),
		term_months=doc.term_months,
	)
	result["referrals"] = calc.referral_reasons(
		sum_insured, doc.auto_accept_limit, doc.max_sum_insured, result["referrals"]
	)
	result["end_date"] = calc.term_end(start, doc.term_months)
	names = {c.coverage_code: c.coverage_name for c in doc.coverages}
	for row in result["coverages"]:
		row["coverage_name"] = names.get(row["coverage_code"])
	return result
