"""Who hears about what: desk notifications, live updates for InsureCore's pages, and the emails."""

import contextlib

import frappe
from frappe import _

from insure_core.utils.roles import ADJUSTER, MANAGER


def publish(kind: str, **data) -> None:
	"""Tell open InsureCore pages that something changed; they reload what they show."""
	with contextlib.suppress(Exception):
		frappe.publish_realtime("insure_update", {"kind": kind, **data}, after_commit=True)


def users_with_roles(roles=(MANAGER,)) -> list[str]:
	users = frappe.get_all(
		"Has Role", filters={"role": ("in", list(roles)), "parenttype": "User"}, pluck="parent", distinct=True
	)
	return [
		u
		for u in frappe.get_all("User", filters={"name": ("in", users or [""]), "enabled": 1}, pluck="name")
		if u not in ("Administrator", "Guest")
	]


def notify(users, subject: str, doctype: str | None = None, name: str | None = None) -> None:
	"""A Notification Log entry (the bell in the desk)."""
	users = sorted({u for u in (users or []) if u and u not in ("Guest", "Administrator")})
	if not users:
		return
	try:
		from frappe.desk.doctype.notification_log.notification_log import enqueue_create_notification

		enqueue_create_notification(
			users,
			{
				"type": "Alert",
				"document_type": doctype,
				"document_name": name,
				"subject": subject,
				"email_content": subject,
				"from_user": frappe.session.user,
			},
		)
	except Exception:
		frappe.log_error(title="InsureCore: could not create a notification")


def can_send_email() -> bool:
	return bool(frappe.conf.get("mail_server")) or bool(
		frappe.db.exists("Email Account", {"enable_outgoing": 1})
	)


# ---------------------------------------------------------------- events
def quote_issued(quote) -> None:
	from insure_core.utils import emails

	if quote.status == "Referred":
		notify(
			users_with_roles(("Insure Underwriter", MANAGER)),
			_("Quote {0} for {1} needs an underwriter").format(quote.name, quote.holder_name),
			"Insure Quote",
			quote.name,
		)
	elif quote.status == "Quoted":
		emails.quote(quote)


def renewal_quoted(quote) -> None:
	from insure_core.utils import emails

	if quote.status == "Quoted":
		emails.renewal(quote)


def policy_issued(policy) -> None:
	from insure_core.utils import emails

	emails.policy_issued(policy)
	publish("policy", name=policy.name)


def policy_status_changed(policy, before: str) -> None:
	from insure_core.utils import emails

	if policy.status in ("In Grace", "Lapsed") and before in ("Active", "In Grace"):
		emails.lapse_notice(policy)
		if policy.agent:
			agent_user = frappe.db.get_value("Insure Agent", policy.agent, "user")
			notify(
				[agent_user],
				_("Policy {0} of {1} is {2}").format(policy.name, policy.holder_name, _(policy.status)),
				"Insure Policy",
				policy.name,
			)


def claim_received(claim) -> None:
	from insure_core.utils import emails

	emails.claim_received(claim)
	notify(
		[claim.adjuster],
		_("New claim {0} on policy {1}").format(claim.name, claim.policy),
		"Insure Claim",
		claim.name,
	)
	if claim.needs_review:
		notify(
			users_with_roles((MANAGER,)),
			_("Claim {0} scored {1} on fraud flags").format(claim.name, claim.fraud_score),
			"Insure Claim",
			claim.name,
		)
	publish("claim", name=claim.name)


def claim_status_changed(claim, before: str) -> None:
	from insure_core.utils import emails

	# no doctype: the event goes to every desk user, so open Claims Boards refresh
	frappe.publish_realtime(
		"insure_claim_update",
		{"name": claim.name, "status": claim.status, "before": before},
		after_commit=True,
	)
	if claim.status == "Pending Approval":
		notify(
			users_with_roles((MANAGER,)),
			_("Claim {0} waits for approval").format(claim.name),
			"Insure Claim",
			claim.name,
		)
	if claim.status in ("Approved", "Rejected", "Settled"):
		emails.claim_update(claim)
	publish("claim", name=claim.name)


def overdue_claim_decisions(today=None) -> int:
	"""Remind adjusters of claims past their decision date (and their managers)."""
	from frappe.utils import nowdate

	rows = frappe.get_all(
		"Insure Claim",
		filters={
			"status": ("in", ("Reported", "Under Assessment", "Pending Approval")),
			"decision_due": ("<", today or nowdate()),
		},
		fields=["name", "adjuster", "holder_name"],
	)
	for row in rows:
		notify(
			[row.adjuster] if row.adjuster else users_with_roles((ADJUSTER, MANAGER)),
			_("Claim {0} of {1} is past its decision date").format(row.name, row.holder_name),
			"Insure Claim",
			row.name,
		)
	return len(rows)
