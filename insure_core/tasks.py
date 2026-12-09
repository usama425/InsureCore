"""Scheduled jobs. Each item runs in its own savepoint, so one bad record does not stop the rest."""

import frappe
from frappe import _
from frappe.utils import cint

from insure_core.utils import billing, policies, renewals, underwriting
from insure_core.utils.settings import clear_cache, get_settings


def _each(items, fn, title):
	done = 0
	for item in items:
		try:
			frappe.db.savepoint("insure_task")
			fn(item)
			done += 1
		except Exception:
			frappe.db.rollback(save_point="insure_task")
			frappe.log_error(title=_("{0}: {1}").format(title, item))
		if not frappe.flags.in_test:
			frappe.db.commit()
	return done


def daily():
	"""Night run: quotes expire, instalments are invoiced, invoices and policies change status, renewals."""
	clear_cache()
	underwriting.expire_quotes()
	billing.invoice_all_due()
	billing.refresh_overdue()
	policies.refresh_all()
	if cint(get_settings().auto_renewal_quotes):
		_each(renewals.due_for_renewal(), renewals.make_renewal_quote, _("Renewal quote"))
	for agent in frappe.get_all("Insure Agent", filters={"is_active": 1}, pluck="name"):
		billing.refresh_agent(agent)


def reminders():
	"""Morning: premium due reminders and claims past their decision date."""
	from insure_core.utils import emails, notify

	emails.premium_reminders()
	notify.overdue_claim_decisions()


def send_daily_digest():
	from insure_core.utils import emails, reports

	emails.daily_digest(reports.digest_figures())
