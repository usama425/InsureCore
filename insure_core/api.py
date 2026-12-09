"""Whitelisted endpoints of the desk screens. Each checks the document permission it acts on."""

import frappe
from frappe import _

from insure_core.utils import billing, claims, parties, policies, renewals, underwriting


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
