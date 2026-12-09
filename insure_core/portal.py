"""The policyholder portal and the public pages (quote, certificate check).

A logged-in website user with the Insure Policyholder role sees only their own policies, invoices and
claims: every call finds their policyholder first and checks the record belongs to it. The quote and
verification endpoints are open to guests and rate-limited.
"""

import hmac

import frappe
from frappe import _
from frappe.rate_limiter import rate_limit
from frappe.utils import cint, flt, getdate, nowdate, validate_email_address
from frappe.utils.password import get_encryption_key

from insure_core.utils import calculations as calc
from insure_core.utils import files, underwriting
from insure_core.utils.parties import policyholder_for_user
from insure_core.utils.settings import currency

POLICY_FIELDS = [
	"name",
	"product",
	"line",
	"status",
	"start_date",
	"end_date",
	"sum_insured",
	"gross_premium",
	"outstanding_amount",
	"next_due_date",
	"paid_to_date",
]


def _holder() -> str:
	holder = policyholder_for_user()
	if not holder:
		frappe.throw(
			_("Your account is not linked to a policyholder. Please contact us."), frappe.PermissionError
		)
	return holder


def _own(doctype: str, name: str):
	doc = frappe.get_doc(doctype, name)
	if doc.get("policyholder") != _holder() or doc.docstatus == 2:
		raise frappe.PermissionError
	return doc


# ---------------------------------------------------------------- pages
def my_policies() -> dict:
	holder = _holder()
	return {
		"holder": frappe.db.get_value("Insure Policyholder", holder, ["name", "holder_name"], as_dict=True),
		"policies": frappe.get_all(
			"Insure Policy",
			filters={"policyholder": holder, "docstatus": 1},
			fields=POLICY_FIELDS,
			order_by="end_date desc",
		),
		"currency": currency(),
	}


def policy_detail(name: str) -> dict:
	policy = _own("Insure Policy", name)
	if policy.docstatus != 1:
		raise frappe.PermissionError
	return {
		"policy": policy,
		"invoices": frappe.get_all(
			"Insure Premium Invoice",
			filters={"policy": name, "docstatus": 1},
			fields=[
				"name",
				"invoice_type",
				"posting_date",
				"due_date",
				"grand_total",
				"outstanding_amount",
				"status",
			],
			order_by="due_date asc",
		),
		"claims": frappe.get_all(
			"Insure Claim",
			filters={"policy": name},
			fields=[
				"name",
				"loss_date",
				"coverage_name",
				"status",
				"claimed_amount",
				"approved_amount",
				"paid_amount",
			],
			order_by="loss_date desc",
		),
		"can_claim": policy.status in ("Active", "In Grace", "Lapsed", "Expired"),
		"currency": currency(),
	}


def my_claims() -> dict:
	holder = _holder()
	return {
		"claims": frappe.get_all(
			"Insure Claim",
			filters={"policyholder": holder},
			fields=[
				"name",
				"policy",
				"coverage_name",
				"loss_date",
				"reported_on",
				"status",
				"claimed_amount",
				"approved_amount",
				"paid_amount",
				"rejection_reason",
			],
			order_by="reported_on desc",
		),
		"currency": currency(),
	}


def claimable_policies() -> list[dict]:
	holder = _holder()
	rows = frappe.get_all(
		"Insure Policy",
		filters={
			"policyholder": holder,
			"docstatus": 1,
			"status": ("in", ("Active", "In Grace", "Lapsed", "Expired")),
		},
		fields=["name", "product", "start_date", "end_date"],
		order_by="end_date desc",
	)
	for row in rows:
		row.coverages = frappe.get_all(
			"Insure Policy Coverage",
			filters={"parent": row.name, "parenttype": "Insure Policy"},
			fields=["coverage_code", "coverage_name"],
			order_by="idx asc",
		)
	return rows


# ---------------------------------------------------------------- claims
@frappe.whitelist(methods=["POST"])
@rate_limit(limit=10, seconds=3600)
def file_claim(
	policy: str,
	coverage_code: str,
	loss_date: str,
	cause: str,
	description: str,
	claimed_amount: float,
	loss_location: str | None = None,
	documents=None,
) -> str:
	doc = _own("Insure Policy", policy)
	if doc.docstatus != 1:
		raise frappe.PermissionError
	if getdate(loss_date) > getdate(nowdate()):
		frappe.throw(_("The loss date cannot be in the future."))
	duplicate = frappe.db.get_value(
		"Insure Claim",
		{
			"policy": policy,
			"coverage_code": coverage_code,
			"loss_date": loss_date,
			"status": ("!=", "Withdrawn"),
		},
		"name",
	)
	if duplicate:
		frappe.throw(_("You already reported this loss as claim {0}.").format(duplicate))
	documents = frappe.parse_json(documents) if isinstance(documents, str) else (documents or [])
	if len(documents) > 8:
		frappe.throw(_("Attach at most 8 files."))
	contents = [
		(
			d.get("document_type") or "Other",
			d.get("file_name"),
			files.decode(d.get("file_name"), d.get("data")),
		)
		for d in documents
	]
	claim = frappe.get_doc(
		{
			"doctype": "Insure Claim",
			"policy": policy,
			"coverage_code": coverage_code,
			"loss_date": loss_date,
			"reported_on": nowdate(),
			"channel": "Portal",
			"cause": (cause or "").strip()[:140],
			"loss_location": (loss_location or "").strip()[:140],
			"description": (description or "").strip()[:5000],
			"claimed_amount": flt(claimed_amount),
		}
	)
	claim.flags.ignore_permissions = True
	claim.insert()
	allowed = {
		o
		for o in frappe.get_meta("Insure Claim Document").get_field("document_type").options.split("\n")
		if o
	}
	for kind, file_name, content in contents:
		url = files.attach("Insure Claim", claim.name, file_name, content)
		claim.append("documents", {"document_type": kind if kind in allowed else "Other", "attachment": url})
	if contents:
		claim.save(ignore_permissions=True)
	return claim.name


# ---------------------------------------------------------------- downloads
DOWNLOADS = {
	("Insure Policy", "schedule"): "Insure Policy Schedule",
	("Insure Policy", "certificate"): "Insure Certificate",
	("Insure Premium Invoice", "invoice"): "Insure Premium Invoice",
	("Insure Claim", "letter"): "Insure Claim Letter",
}


@frappe.whitelist()
def download(doctype: str, name: str, what: str):
	print_format = DOWNLOADS.get((doctype, what))
	if not print_format:
		frappe.throw(_("Not available."))
	doc = _own(doctype, name)
	if doctype == "Insure Claim" and doc.status not in (
		"Approved",
		"Partly Paid",
		"Settled",
		"Rejected",
		"Closed",
	):
		frappe.throw(_("The claim letter is ready once the claim is decided."))
	if doctype != "Insure Claim" and doc.docstatus != 1:
		frappe.throw(_("Not available."))
	frappe.local.flags.ignore_print_permissions = True
	try:
		pdf = frappe.get_print(doctype, name, print_format=print_format, as_pdf=True)
	finally:
		frappe.local.flags.ignore_print_permissions = False
	frappe.local.response.filename = f"{name}-{what}.pdf"
	frappe.local.response.filecontent = pdf
	frappe.local.response.type = "download"


# ---------------------------------------------------------------- public quote
def online_products() -> list[dict]:
	products = frappe.get_all(
		"Insure Product",
		filters={"is_active": 1, "sell_online": 1},
		fields=["name", "product_name", "line", "risk_type", "term_months", "allow_installments"],
		order_by="product_name asc",
	)
	for p in products:
		p.coverages = frappe.get_all(
			"Insure Product Coverage",
			filters={"parent": p.name, "parenttype": "Insure Product"},
			fields=["coverage_code", "coverage_name", "is_mandatory"],
			order_by="idx asc",
		)
	return products


def _online_product(product: str):
	if not frappe.db.get_value("Insure Product", {"name": product, "is_active": 1, "sell_online": 1}):
		frappe.throw(_("This product cannot be quoted online."))


def _age(birth_date) -> int | None:
	return calc.age_on(birth_date, nowdate()) if birth_date else None


@frappe.whitelist(allow_guest=True)
@rate_limit(limit=60, seconds=3600)
def price_online(
	product: str,
	sum_insured: float,
	start_date: str | None = None,
	birth_date: str | None = None,
	risk_year=None,
	zone: str | None = None,
	claim_free_years=0,
	instalment_plan: str | None = None,
	coverages=None,
) -> dict:
	_online_product(product)
	if isinstance(coverages, str):
		coverages = frappe.parse_json(coverages)
	if start_date and getdate(start_date) < getdate(nowdate()):
		frappe.throw(_("Cover cannot start in the past."))
	result = underwriting.quick_price(
		product,
		flt(sum_insured),
		start_date,
		_age(birth_date),
		risk_year,
		zone,
		0,
		min(cint(claim_free_years), 10),
		instalment_plan,
		coverages,
	)
	return {
		"net_premium": result["net_premium"],
		"policy_fee": result["policy_fee"],
		"premium_tax": result["premium_tax"],
		"gross_premium": result["gross_premium"],
		"coverages": result["coverages"],
		"needs_underwriter": bool(result["referrals"]),
		"end_date": result["end_date"],
	}


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=5, seconds=3600)
def request_quote(details, risk) -> dict:
	"""Turn the website calculation into a real quote, for a new or the logged-in policyholder."""
	details, risk = frappe._dict(frappe.parse_json(details)), frappe._dict(frappe.parse_json(risk))
	_online_product(risk.product)
	holder = policyholder_for_user()
	if not holder:
		email = (details.email or "").strip().lower()
		if not email or not validate_email_address(email):
			frappe.throw(_("Enter a valid email address."))
		existing = frappe.db.get_value(
			"Insure Policyholder", {"email": email}, ["name", "user"], as_dict=True
		)
		if existing and existing.user:
			frappe.throw(_("You already have an account with us: please log in to ask for a quote."))
		if existing:
			holder = existing.name
		else:
			doc = frappe.get_doc(
				{
					"doctype": "Insure Policyholder",
					"holder_type": "Individual",
					"holder_name": (details.full_name or "").strip()[:140] or email,
					"email": email,
					"mobile": (details.mobile or "").strip()[:30],
					"date_of_birth": risk.birth_date or None,
					"city": (details.city or "").strip()[:140],
				}
			)
			doc.flags.ignore_permissions = True
			doc.insert()
			holder = doc.name
	quote = frappe.get_doc(
		{
			"doctype": "Insure Quote",
			"policyholder": holder,
			"product": risk.product,
			"start_date": risk.start_date or nowdate(),
			"sum_insured": flt(risk.sum_insured),
			"rating_zone": risk.zone,
			"claim_free_years": min(cint(risk.claim_free_years), 10),
			"instalment_plan": risk.instalment_plan or None,
			"risk_items": [
				{
					"item_type": risk.item_type or "Other",
					"description": (risk.item_description or risk.product)[:140],
					"identifier": (risk.identifier or "")[:140],
					"year_made": cint(risk.risk_year) or None,
					"value": flt(risk.sum_insured),
				}
			],
			"decision_notes": _("Requested on the website"),
		}
	)
	chosen = set(
		frappe.parse_json(risk.coverages) if isinstance(risk.coverages, str) else (risk.coverages or [])
	)
	underwriting.fill_coverages(quote, underwriting.product_doc(risk.product))
	if chosen:
		for row in quote.coverages:
			row.selected = 1 if row.is_mandatory or row.coverage_code in chosen else 0
	quote.flags.ignore_permissions = True
	quote.insert()
	status = underwriting.issue(quote)
	return {"quote": quote.name, "status": status, "gross_premium": quote.gross_premium}


# ---------------------------------------------------------------- certificate check
@frappe.whitelist(allow_guest=True)
@rate_limit(limit=30, seconds=3600)
def verify(policy: str, code: str) -> dict:
	policy = (policy or "").strip().upper()
	expected = calc.verification_code(policy, get_encryption_key())
	doc = frappe.db.get_value(
		"Insure Policy",
		{"name": policy, "docstatus": 1},
		["name", "holder_name", "product", "start_date", "end_date", "status", "verification_code"],
		as_dict=True,
	)
	if (
		not doc
		or not hmac.compare_digest(expected, (code or "").strip().upper())
		or doc.verification_code != expected
	):
		return {"valid": False}
	name = doc.holder_name or ""
	masked = " ".join(w[:1] + "*" * max(len(w) - 1, 0) for w in name.split())
	return {
		"valid": True,
		"policy": doc.name,
		"holder": masked,
		"product": doc.product,
		"start_date": str(doc.start_date),
		"end_date": str(doc.end_date),
		"status": doc.status,
		"in_force": doc.status in ("Active", "In Grace")
		and getdate(doc.start_date) <= getdate(nowdate()) <= getdate(doc.end_date),
	}
