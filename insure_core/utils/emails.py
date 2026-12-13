"""InsureCore's emails to policyholders and managers. A failed email never stops the action that sent it."""

import frappe
from frappe import _
from frappe.utils import add_days, cint, format_date, get_url, nowdate

from insure_core.utils.notify import can_send_email, users_with_roles
from insure_core.utils.roles import MANAGER
from insure_core.utils.settings import desk_url, get_settings, insurer_name, setting_int


def _on(flag: str) -> bool:
	return bool(cint(get_settings().get(flag)))


def _send(recipients, subject: str, template: str, args: dict, reference=None, attach_print=None) -> bool:
	recipients = [r for r in dict.fromkeys(recipients or []) if r and r not in ("Administrator", "Guest")]
	if not recipients or not can_send_email() or frappe.flags.in_test or frappe.flags.in_insure_demo:
		return False
	try:
		attachments = None
		if attach_print:
			attachments = [
				frappe.attach_print(attach_print[0], attach_print[1], print_format=attach_print[2])
			]
		frappe.sendmail(
			recipients=recipients,
			subject=subject,
			template=template,
			args={"site_url": get_url(), "insurer": insurer_name(), "settings": get_settings(), **args},
			reference_doctype=reference.doctype if reference else None,
			reference_name=reference.name if reference else None,
			attachments=attachments,
			delayed=True,
		)
	except Exception:
		frappe.log_error(title=f"InsureCore: could not send {template}")
		return False
	else:
		return True


def holder_email(policyholder: str) -> list[str]:
	email = frappe.db.get_value("Insure Policyholder", policyholder, "email")
	return [email] if email else []


def quote(doc) -> bool:
	if not _on("send_policy_emails"):
		return False
	return _send(
		holder_email(doc.policyholder),
		_("Your {0} quote {1}").format(doc.product, doc.name),
		"ic_quote",
		{"quote": doc, "valid_till": format_date(doc.valid_till) if doc.valid_till else ""},
		doc,
		("Insure Quote", doc.name, "Insure Quote"),
	)


def renewal(doc) -> bool:
	if not _on("send_policy_emails"):
		return False
	return _send(
		holder_email(doc.policyholder),
		_("Time to renew policy {0}").format(doc.renewal_of),
		"ic_renewal",
		{"quote": doc, "start": format_date(doc.start_date), "link": get_url("/my-policies")},
		doc,
		("Insure Quote", doc.name, "Insure Quote"),
	)


def policy_issued(doc) -> bool:
	if not _on("send_policy_emails"):
		return False
	return _send(
		holder_email(doc.policyholder),
		_("Your policy {0} is issued").format(doc.name),
		"ic_policy_issued",
		{
			"policy": doc,
			"start": format_date(doc.start_date),
			"end": format_date(doc.end_date),
			"link": get_url(f"/my-policies/{doc.name}"),
		},
		doc,
		("Insure Policy", doc.name, "Insure Policy Schedule"),
	)


def lapse_notice(doc) -> bool:
	if not _on("send_premium_reminders"):
		return False
	return _send(
		holder_email(doc.policyholder),
		_("Policy {0}: premium overdue").format(doc.name)
		if doc.status == "In Grace"
		else _("Policy {0} has lapsed").format(doc.name),
		"ic_lapse_notice",
		{
			"policy": doc,
			"grace_end": format_date(add_days(doc.next_due_date, setting_int("grace_days", 30)))
			if doc.next_due_date
			else "",
			"link": get_url(f"/my-policies/{doc.name}"),
		},
		doc,
	)


def premium_due(invoice) -> bool:
	return _send(
		holder_email(invoice.policyholder),
		_("Premium {0} due on {1}").format(invoice.name, format_date(invoice.due_date)),
		"ic_premium_due",
		{
			"invoice": invoice,
			"due": format_date(invoice.due_date),
			"link": get_url(f"/my-policies/{invoice.policy}"),
		},
		invoice,
		("Insure Premium Invoice", invoice.name, "Insure Premium Invoice"),
	)


def claim_received(claim) -> bool:
	if not _on("send_claim_emails"):
		return False
	return _send(
		holder_email(claim.policyholder),
		_("We received your claim {0}").format(claim.name),
		"ic_claim_received",
		{
			"claim": claim,
			"loss": format_date(claim.loss_date),
			"due": format_date(claim.decision_due) if claim.decision_due else "",
			"link": get_url("/my-claims"),
		},
		claim,
	)


def claim_update(claim) -> bool:
	if not _on("send_claim_emails"):
		return False
	letter = (
		("Insure Claim", claim.name, "Insure Claim Letter")
		if claim.status in ("Approved", "Rejected")
		else None
	)
	return _send(
		holder_email(claim.policyholder),
		_("Claim {0}: {1}").format(claim.name, _(claim.status)),
		"ic_claim_update",
		{"claim": claim, "link": get_url("/my-claims")},
		claim,
		letter,
	)


def premium_reminders(today=None) -> int:
	"""Unpaid invoices falling due in the reminder window, once each."""
	if not _on("send_premium_reminders"):
		return 0
	day = add_days(today or nowdate(), setting_int("reminder_days_before", 7))
	sent = 0
	for name in frappe.get_all(
		"Insure Premium Invoice",
		filters={"docstatus": 1, "status": ("in", ("Unpaid", "Partly Paid")), "due_date": day},
		pluck="name",
	):
		sent += premium_due(frappe.get_doc("Insure Premium Invoice", name))
	return sent


def daily_digest(figures: dict) -> bool:
	if not _on("send_daily_digest"):
		return False
	return _send(
		users_with_roles((MANAGER,)),
		_("InsureCore digest for {0}").format(format_date(nowdate())),
		"ic_digest",
		{"f": figures, "link": desk_url("insurecore", full=True)},
	)
