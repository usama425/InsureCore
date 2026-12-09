"""Policyholders and agents: who a user is, their commission rates and portal accounts."""

import frappe
from frappe import _
from frappe.utils import flt, getdate, nowdate

from insure_core.utils.roles import AGENT, POLICYHOLDER
from insure_core.utils.settings import request_cache


def agent_for_user(user: str | None = None) -> str | None:
	user = user or frappe.session.user
	cache = request_cache("agent_for_user")
	if user not in cache:
		cache[user] = frappe.db.get_value("Insure Agent", {"user": user, "is_active": 1}, "name")
	return cache[user]


def policyholder_for_user(user: str | None = None) -> str | None:
	user = user or frappe.session.user
	if user == "Guest":
		return None
	cache = request_cache("policyholder_for_user")
	if user not in cache:
		cache[user] = frappe.db.get_value("Insure Policyholder", {"user": user}, "name")
	return cache[user]


def commission_rate(agent: str | None, product: str, renewal: bool = False) -> float:
	"""The agent's rate for the product, else the agent's override, else the product's default."""
	if not agent:
		return 0.0
	field = "renewal_percent" if renewal else "commission_percent"
	row = frappe.db.get_value(
		"Insure Agent Rate", {"parent": agent, "parenttype": "Insure Agent", "product": product}, field
	)
	if row is not None and (flt(row) or not renewal):
		return flt(row)
	override = frappe.db.get_value("Insure Agent", agent, "commission_percent")
	if flt(override):
		return flt(override)
	return flt(
		frappe.db.get_value(
			"Insure Product", product, "renewal_commission_percent" if renewal else "commission_percent"
		)
	)


def check_insurable(policyholder: str) -> None:
	blocked, reason, kyc = frappe.db.get_value(
		"Insure Policyholder", policyholder, ["blocked", "blocked_reason", "kyc_status"]
	)
	if blocked:
		frappe.throw(
			_("{0} is marked Do Not Insure: {1}").format(policyholder, reason or _("no reason given")),
			title=_("Cannot Insure"),
		)
	if kyc == "Rejected":
		frappe.throw(
			_("The identity check of {0} was rejected.").format(policyholder), title=_("Cannot Insure")
		)


def check_agent(agent: str | None, on=None) -> None:
	if not agent:
		return
	active, expiry = frappe.db.get_value("Insure Agent", agent, ["is_active", "licence_expiry"])
	if not active:
		frappe.throw(_("Agent {0} is not active.").format(agent))
	if expiry and getdate(expiry) < getdate(on or nowdate()):
		frappe.throw(
			_("The licence of agent {0} expired on {1}.").format(agent, frappe.format(expiry, "Date"))
		)


def ensure_portal_user(policyholder) -> str:
	"""A website user with the Insure Policyholder role, so the policyholder can use the portal."""
	doc = (
		frappe.get_doc("Insure Policyholder", policyholder) if isinstance(policyholder, str) else policyholder
	)
	if doc.user:
		return doc.user
	if not doc.email:
		frappe.throw(_("Add an email address to {0} first.").format(doc.holder_name))
	user = frappe.db.get_value("User", {"email": doc.email}, "name")
	if user and frappe.db.exists("Insure Policyholder", {"user": user, "name": ("!=", doc.name)}):
		frappe.throw(_("{0} already belongs to another policyholder.").format(doc.email))
	if not user:
		first, _sep, last = doc.holder_name.partition(" ")
		new_user = frappe.get_doc(
			{
				"doctype": "User",
				"email": doc.email,
				"first_name": first,
				"last_name": last,
				"user_type": "Website User",
				"send_welcome_email": 1,
			}
		)
		new_user.flags.ignore_permissions = True
		new_user.insert()
		user = new_user.name
	user_doc = frappe.get_doc("User", user)
	if POLICYHOLDER not in [r.role for r in user_doc.roles]:
		user_doc.flags.ignore_permissions = True
		user_doc.add_roles(POLICYHOLDER)
	doc.db_set("user", user)
	request_cache("policyholder_for_user").pop(user, None)
	return user


def give_agent_role(user: str) -> None:
	if user and AGENT not in frappe.get_roles(user):
		user_doc = frappe.get_doc("User", user)
		user_doc.flags.ignore_permissions = True
		user_doc.add_roles(AGENT)
