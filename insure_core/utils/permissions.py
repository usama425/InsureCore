"""Row-level access: an agent sees only their own book; a policyholder only their own records.

Staff (managers, underwriters, adjusters, billing officers) see everything their role allows. A user
whose only InsureCore role is Insure Agent is limited to records with their agent on them. Website
users with the Insure Policyholder role reach their own invoices, receipts and claims (portal).
"""

import frappe

from insure_core.utils.parties import agent_for_user, policyholder_for_user
from insure_core.utils.roles import AGENT, POLICYHOLDER, STAFF, roles

# DocType → how the agent is found on it
AGENT_FIELD = {
	"Insure Policyholder": "`tabInsure Policyholder`.`agent`",
	"Insure Quote": "`tabInsure Quote`.`agent`",
	"Insure Policy": "`tabInsure Policy`.`agent`",
	"Insure Claim": "`tabInsure Claim`.`agent`",
	"Insure Premium Invoice": "`tabInsure Premium Invoice`.`agent`",
	"Insure Commission": "`tabInsure Commission`.`agent`",
	"Insure Commission Statement": "`tabInsure Commission Statement`.`agent`",
}
POLICY_CHILDREN = ("Insure Endorsement", "Insure Referral")
HOLDER_DOCTYPES = ("Insure Premium Invoice", "Insure Premium Receipt", "Insure Claim")


def _agent_only(user: str) -> str | None:
	mine = roles(user)
	if "System Manager" in mine or mine & set(STAFF) or AGENT not in mine:
		return None
	return agent_for_user(user) or "__none__"


def _holder_only(user: str) -> str | None:
	mine = roles(user)
	if "System Manager" in mine or mine & {*STAFF, AGENT} or POLICYHOLDER not in mine:
		return None
	return policyholder_for_user(user) or "__none__"


def query_conditions(user: str | None = None, doctype: str | None = None) -> str:
	user = user or frappe.session.user
	agent = _agent_only(user)
	if agent:
		escaped = frappe.db.escape(agent)
		if doctype in AGENT_FIELD:
			return f"{AGENT_FIELD[doctype]} = {escaped}"
		if doctype == "Insure Endorsement":
			return f"`tabInsure Endorsement`.`policy` in (select name from `tabInsure Policy` where agent = {escaped})"
		if doctype == "Insure Referral":
			return f"`tabInsure Referral`.`quote` in (select name from `tabInsure Quote` where agent = {escaped})"
		return ""
	holder = _holder_only(user)
	if holder and doctype in HOLDER_DOCTYPES:
		return f"`tab{doctype}`.`policyholder` = {frappe.db.escape(holder)}"
	return ""


def has_permission(doc, ptype=None, user=None) -> bool:
	user = user or frappe.session.user
	agent = _agent_only(user)
	if agent:
		if doc.doctype in AGENT_FIELD:
			return doc.get("agent") == agent
		if doc.doctype == "Insure Endorsement":
			return frappe.db.get_value("Insure Policy", doc.policy, "agent") == agent
		if doc.doctype == "Insure Referral":
			return frappe.db.get_value("Insure Quote", doc.quote, "agent") == agent
		return True
	holder = _holder_only(user)
	if holder and doc.doctype in HOLDER_DOCTYPES:
		return doc.get("policyholder") == holder
	return True


def _make(doctype):
	def conditions(user=None, doctype=doctype):
		return query_conditions(user, doctype)

	return conditions


policyholder_query = _make("Insure Policyholder")
quote_query = _make("Insure Quote")
policy_query = _make("Insure Policy")
claim_query = _make("Insure Claim")
invoice_query = _make("Insure Premium Invoice")
receipt_query = _make("Insure Premium Receipt")
commission_query = _make("Insure Commission")
statement_query = _make("Insure Commission Statement")
endorsement_query = _make("Insure Endorsement")
referral_query = _make("Insure Referral")
