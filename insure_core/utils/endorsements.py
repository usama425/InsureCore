"""Endorsements: mid-term changes to an issued policy.

A change of sum insured, coverages or risk items is re-rated the way the original quote was (its rates,
loadings and no-claim discount) and charged or refunded pro rata for the rest of the term. A change of
policyholder details costs nothing. A cancellation keeps the earned premium (pro rata, or short rate
by the product's table) and refunds or charges the difference against what was billed.

The policy is changed in place when the endorsement is submitted. A snapshot of what it replaced is
kept on the endorsement, so cancelling the latest endorsement puts the policy back.
"""

import json

import frappe
from frappe import _
from frappe.utils import cint, flt, getdate

from insure_core.utils import calculations as calc
from insure_core.utils import underwriting
from insure_core.utils.policies import IN_FORCE
from insure_core.utils.settings import setting_float

PRICED = ("Change Sum Insured", "Add or Remove Coverage", "Change Risk Items")
ITEM_FIELDS = ("item_type", "description", "identifier", "year_made", "value", "details")
COVERAGE_FIELDS = (
	"coverage_code",
	"coverage_name",
	"limit_amount",
	"deductible",
	"deductible_percent",
	"co_insurance_percent",
	"premium",
	"paid_claims",
)


def _rows(rows, fields) -> list[dict]:
	return [{f: r.get(f) for f in fields} for r in rows]


# ---------------------------------------------------------------- re-rating
def reprice(policy, sum_insured=None, codes=None, limits=None, risk_items=None):
	"""An unsaved quote with the changed cover, rated with the original quote's rates and loadings."""
	quote = frappe.get_doc("Insure Quote", policy.quote)
	product = underwriting.product_doc(policy.product)
	temp = frappe.new_doc("Insure Quote")
	for field in (
		"policyholder",
		"product",
		"start_date",
		"rating_zone",
		"prior_claims",
		"claim_free_years",
		"instalment_plan",
		"underwriter_loading_percent",
	):
		temp.set(field, quote.get(field))
	temp.sum_insured = flt(sum_insured) or flt(policy.sum_insured)
	temp.set("risk_items", _rows(risk_items if risk_items is not None else policy.risk_items, ITEM_FIELDS))
	codes = set(codes) if codes is not None else {c.coverage_code for c in policy.coverages}
	limits = limits or {}
	current = {c.coverage_code: flt(c.limit_amount) for c in policy.coverages}
	quoted = {r.coverage_code: r for r in quote.coverages}
	for cov in product.coverages:
		code = cov.coverage_code
		if code not in codes:
			continue
		if flt(limits.get(code)):
			limit = flt(limits[code])
		elif sum_insured is None and code in current:
			limit = current[code]
		else:
			limit = calc.coverage_limit(cov.as_dict(), temp.sum_insured)
		rated = quoted.get(code) or cov
		temp.append(
			"coverages",
			{
				"selected": 1,
				"coverage_code": code,
				"coverage_name": cov.coverage_name,
				"is_mandatory": cov.is_mandatory,
				"rate_type": rated.rate_type,
				"rate": rated.rate,
				"limit_amount": limit,
				"deductible": cov.deductible,
				"deductible_percent": cov.deductible_percent,
				"co_insurance_percent": cov.co_insurance_percent,
			},
		)
	if not temp.coverages:
		frappe.throw(_("The policy must keep at least one coverage."))
	underwriting.price(temp)
	return temp


def billed_net(policy) -> float:
	"""Net premium billed so far: the instalments invoiced plus earlier endorsements."""
	gross = flt(policy.gross_premium)
	share = flt(policy.net_premium) / gross if gross else 0
	invoiced = sum(flt(r.amount) for r in policy.instalments if r.invoice and r.status != "Cancelled")
	changes = frappe.get_all(
		"Insure Endorsement",
		filters={"policy": policy.name, "docstatus": 1, "endorsement_type": ("in", PRICED)},
		pluck="net_adjustment",
	)
	return calc.money(invoiced * share + sum(flt(c) for c in changes))


def premium_changes(policy) -> tuple[float, list]:
	"""The policy's original net premium and the (date, annual change) of each priced endorsement."""
	rows = frappe.get_all(
		"Insure Endorsement",
		filters={"policy": policy.name, "docstatus": 1, "endorsement_type": ("in", PRICED)},
		fields=["effective_date", "old_annual_premium", "new_annual_premium"],
		order_by="effective_date asc, creation asc",
	)
	changes = [(r.effective_date, flt(r.new_annual_premium) - flt(r.old_annual_premium)) for r in rows]
	return calc.money(flt(policy.net_premium) - sum(d for _day, d in changes)), changes


# ---------------------------------------------------------------- validate
def validate(doc) -> None:
	policy = frappe.get_doc("Insure Policy", doc.policy)
	if policy.docstatus != 1:
		frappe.throw(_("Policy {0} is not issued.").format(doc.policy))
	if policy.status not in (*IN_FORCE, "Lapsed") or (
		policy.status == "Lapsed" and doc.endorsement_type != "Cancellation"
	):
		frappe.throw(_("Policy {0} is {1}.").format(doc.policy, _(policy.status)))
	effective = getdate(doc.effective_date)
	if not getdate(policy.start_date) <= effective <= getdate(policy.end_date):
		frappe.throw(_("The change must take effect inside the policy period."))
	later = frappe.db.get_value(
		"Insure Endorsement",
		{"policy": doc.policy, "docstatus": 1, "effective_date": (">", effective), "name": ("!=", doc.name)},
		"name",
	)
	if later:
		frappe.throw(_("Endorsement {0} takes effect later: date this one on or after it.").format(later))
	doc.old_annual_premium = policy.net_premium
	doc.new_annual_premium = policy.net_premium
	doc.days_remaining = calc.days_inclusive(effective, policy.end_date)
	doc.net_adjustment = 0
	notes = []
	kind = doc.endorsement_type
	temp = None
	if kind == "Change Sum Insured":
		if flt(doc.new_sum_insured) <= 0 or abs(flt(doc.new_sum_insured) - flt(policy.sum_insured)) < 0.005:
			frappe.throw(_("Enter the new sum insured."))
		product = underwriting.product_doc(policy.product)
		if flt(product.max_sum_insured) and flt(doc.new_sum_insured) > flt(product.max_sum_insured):
			frappe.throw(
				_("{0} insures at most {1}.").format(
					policy.product, frappe.format(product.max_sum_insured, "Currency")
				)
			)
		temp = reprice(policy, sum_insured=doc.new_sum_insured)
		notes.append(_("Sum insured {0} → {1}").format(flt(policy.sum_insured), flt(doc.new_sum_insured)))
	elif kind == "Add or Remove Coverage":
		temp = _coverage_change(doc, policy, notes)
	elif kind == "Change Risk Items":
		if not doc.risk_items:
			frappe.throw(_("List the risk items the policy covers from now on."))
		temp = reprice(policy, risk_items=doc.risk_items)
	elif kind == "Change Policyholder Details":
		if not (doc.new_holder_name or doc.new_address):
			frappe.throw(_("Enter the new name or address."))
	elif kind == "Cancellation":
		_cancellation(doc, policy, notes)
	if temp is not None:
		doc.new_annual_premium = temp.net_premium
		doc.net_adjustment = calc.endorsement_adjustment(
			policy.net_premium, temp.net_premium, policy.start_date, policy.end_date, effective
		)
		notes.append(
			_("Annual premium {0} → {1}, {2} day(s) left").format(
				flt(policy.net_premium), flt(temp.net_premium), doc.days_remaining
			)
		)
		doc.flags.repriced = temp
	tax = calc.money(calc.pct_of(doc.net_adjustment, setting_float("premium_tax_percent")))
	doc.premium_adjustment = calc.money(flt(doc.net_adjustment) + tax)
	if tax:
		notes.append(_("Premium tax {0}").format(tax))
	doc.calculation_notes = "\n".join(notes)


def _coverage_change(doc, policy, notes):
	if not doc.coverages:
		frappe.throw(_("Add the coverages to add or remove."))
	product = underwriting.product_doc(policy.product)
	offered = {c.coverage_code: c for c in product.coverages}
	codes = {c.coverage_code for c in policy.coverages}
	limits = {}
	for row in doc.coverages:
		row.coverage_code = (row.coverage_code or "").strip().upper()
		cov = offered.get(row.coverage_code)
		if not cov:
			frappe.throw(
				_("Row {0}: {1} is not a coverage of {2}.").format(row.idx, row.coverage_code, policy.product)
			)
		row.coverage_name = cov.coverage_name
		if row.action == "Add":
			if row.coverage_code in codes:
				frappe.throw(_("Row {0}: the policy already has {1}.").format(row.idx, cov.coverage_name))
			codes.add(row.coverage_code)
			limits[row.coverage_code] = flt(row.limit_amount)
			notes.append(_("Add {0}").format(cov.coverage_name))
		else:
			if row.coverage_code not in codes:
				frappe.throw(_("Row {0}: the policy does not have {1}.").format(row.idx, cov.coverage_name))
			if cov.is_mandatory:
				frappe.throw(_("Row {0}: {1} is mandatory.").format(row.idx, cov.coverage_name))
			codes.discard(row.coverage_code)
			notes.append(_("Remove {0}").format(cov.coverage_name))
	temp = reprice(policy, codes=codes, limits=limits)
	premiums = {r.coverage_code: (flt(r.premium), flt(r.limit_amount)) for r in temp.coverages}
	current = {c.coverage_code: flt(c.premium) for c in policy.coverages}
	for row in doc.coverages:
		row.premium, limit = premiums.get(row.coverage_code, (current.get(row.coverage_code, 0), 0))
		if row.action == "Add":
			row.limit_amount = limit
	return temp


def _cancellation(doc, policy, notes):
	product = underwriting.product_doc(policy.product)
	doc.cancellation_method = doc.cancellation_method or product.cancellation_method
	original, changes = premium_changes(policy)
	earned_pr = calc.earned_with_changes(
		original, policy.start_date, policy.end_date, doc.effective_date, changes
	)
	result = calc.cancellation(
		policy.net_premium,
		billed_net(policy),
		policy.start_date,
		policy.end_date,
		doc.effective_date,
		doc.cancellation_method,
		[r.as_dict() for r in product.short_rate_table],
		0 if doc.waive_cancellation_fee else product.cancellation_fee,
		policy.claims_paid,
		cint(product.no_refund_after_claim),
		product.term_months,
		pro_rata_earned=earned_pr,
	)
	doc.new_annual_premium = result["earned"]
	doc.net_adjustment = result["adjustment"]
	notes.extend(_(n) for n in result["notes"])
	notes.append(_("Earned {0}; billed {1}").format(result["earned"], billed_net(policy)))


# ---------------------------------------------------------------- submit and cancel
def _replace_children(parent, fieldname: str, rows: list[dict]) -> None:
	child = parent.meta.get_field(fieldname).options
	frappe.db.delete(child, {"parent": parent.name, "parenttype": parent.doctype, "parentfield": fieldname})
	parent.set(fieldname, [])
	for row in rows:
		parent.append(fieldname, row).db_insert()


def _premium_values(policy, net) -> dict:
	fee = flt(policy.policy_fee)
	tax = calc.money(calc.pct_of(flt(net) + fee, setting_float("premium_tax_percent")))
	return {
		"net_premium": calc.money(net),
		"premium_tax": tax,
		"gross_premium": calc.money(flt(net) + fee + tax),
	}


def on_submit(doc) -> None:
	policy = frappe.get_doc("Insure Policy", doc.policy)
	snapshot = {
		"sum_insured": policy.sum_insured,
		"net_premium": policy.net_premium,
		"premium_tax": policy.premium_tax,
		"gross_premium": policy.gross_premium,
		"status": policy.status,
		"coverages": _rows(policy.coverages, COVERAGE_FIELDS),
		"risk_items": _rows(policy.risk_items, ITEM_FIELDS),
		"instalments": [{"name": r.name, "status": r.status} for r in policy.instalments],
	}
	kind = doc.endorsement_type
	values = {}
	if kind in PRICED:
		temp = doc.flags.repriced or reprice(
			policy,
			sum_insured=doc.new_sum_insured if kind == "Change Sum Insured" else None,
			codes=None if kind != "Add or Remove Coverage" else _codes_after(doc, policy),
			risk_items=doc.risk_items if kind == "Change Risk Items" else None,
		)
		values.update(_premium_values(policy, temp.net_premium))
		paid = {c.coverage_code: flt(c.paid_claims) for c in policy.coverages}
		_replace_children(
			policy,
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
					"paid_claims": paid.get(r.coverage_code, 0),
				}
				for r in temp.coverages
			],
		)
		if kind == "Change Sum Insured":
			values["sum_insured"] = flt(doc.new_sum_insured)
		if kind == "Change Risk Items":
			_replace_children(policy, "risk_items", _rows(doc.risk_items, ITEM_FIELDS))
	elif kind == "Change Policyholder Details":
		holder = frappe.get_doc("Insure Policyholder", policy.policyholder)
		snapshot["holder"] = {"holder_name": holder.holder_name, "address": holder.address}
		if doc.new_holder_name:
			holder.holder_name = doc.new_holder_name
		if doc.new_address:
			holder.address = doc.new_address
		holder.flags.ignore_permissions = True
		holder.save()
		if doc.new_holder_name:
			values["holder_name"] = holder.holder_name
	elif kind == "Cancellation":
		values.update(
			{
				"status": "Cancelled",
				"cancelled_on": doc.effective_date,
				"cancellation_reason": doc.reason,
				"refund_amount": max(-flt(doc.premium_adjustment), 0),
			}
		)
		for row in policy.instalments:
			if not row.invoice:
				frappe.db.set_value(
					"Insure Instalment", row.name, "status", "Cancelled", update_modified=False
				)
	doc.db_set("snapshot", json.dumps(snapshot, default=str))
	if values:
		frappe.db.set_value("Insure Policy", policy.name, values)
	policy.add_comment("Info", _("Endorsement {0}: {1}").format(doc.name, _(kind)))
	invoice_adjustment(doc, frappe.get_doc("Insure Policy", policy.name))


def invoice_adjustment(doc, policy) -> str | None:
	"""Bill a premium increase, or make a refund invoice for a decrease."""
	from insure_core.utils import billing

	net = flt(doc.net_adjustment)
	if abs(flt(doc.premium_adjustment)) < calc.EPS:
		return None
	due = max(getdate(doc.effective_date), getdate(doc.posting_date))
	return billing.make_invoice(
		policy,
		"Endorsement" if flt(doc.premium_adjustment) > 0 else "Refund",
		due,
		net,
		0,
		calc.money(flt(doc.premium_adjustment) - net),
		endorsement=doc.name,
	)


def _codes_after(doc, policy) -> set:
	codes = {c.coverage_code for c in policy.coverages}
	for row in doc.coverages:
		(codes.add if row.action == "Add" else codes.discard)(row.coverage_code)
	return codes


def before_cancel(doc) -> None:
	later = frappe.db.get_value(
		"Insure Endorsement",
		{"policy": doc.policy, "docstatus": 1, "name": ("!=", doc.name), "creation": (">", doc.creation)},
		"name",
	)
	if later:
		frappe.throw(_("Cancel the later endorsement {0} first.").format(later))
	if not doc.snapshot:
		frappe.throw(_("This endorsement has no snapshot to restore."))
	if doc.premium_invoice:
		_cancel_invoice(doc.premium_invoice)


def _cancel_invoice(name: str) -> None:
	"""Cancel the endorsement's invoice, with the credit note that set a refund off."""
	for receipt in frappe.get_all(
		"Insure Premium Receipt",
		filters={"docstatus": 1, "mode_of_payment": "Credit Note", "reference_no": name},
		pluck="name",
	):
		doc = frappe.get_doc("Insure Premium Receipt", receipt)
		doc.flags.ignore_permissions = True
		doc.cancel()
	invoice = frappe.get_doc("Insure Premium Invoice", name)
	if invoice.docstatus == 1:
		invoice.flags.ignore_permissions = True
		invoice.cancel()


def on_cancel(doc) -> None:
	snapshot = json.loads(doc.snapshot)
	policy = frappe.get_doc("Insure Policy", doc.policy)
	values = {k: snapshot[k] for k in ("sum_insured", "net_premium", "premium_tax", "gross_premium")}
	if doc.endorsement_type in PRICED:
		_replace_children(policy, "coverages", snapshot["coverages"])
		_replace_children(policy, "risk_items", snapshot["risk_items"])
	if doc.endorsement_type == "Change Policyholder Details" and snapshot.get("holder"):
		holder = frappe.get_doc("Insure Policyholder", policy.policyholder)
		holder.update(snapshot["holder"])
		holder.flags.ignore_permissions = True
		holder.save()
		values["holder_name"] = holder.holder_name
	if doc.endorsement_type == "Cancellation":
		values.update(
			{
				"status": snapshot["status"],
				"cancelled_on": None,
				"cancellation_reason": None,
				"refund_amount": 0,
			}
		)
		for row in snapshot["instalments"]:
			frappe.db.set_value(
				"Insure Instalment", row["name"], "status", row["status"], update_modified=False
			)
	frappe.db.set_value("Insure Policy", policy.name, values)
	doc.db_set("snapshot", None)
	from insure_core.utils import policies

	policies.refresh(policy.name)
