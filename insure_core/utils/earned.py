"""Earned and unearned premium of the book, for the reports.

A policy earns its net premium evenly over its days (the 1/365th method). A cancelled policy earns
the premium its cancellation kept, over the days it was on cover.
"""

import frappe
from frappe.utils import add_days, flt, getdate

from insure_core.utils import calculations as calc


def policies_in(from_date, to_date, extra: dict | None = None) -> list:
	"""Issued policies on cover for at least one day of the period, with their effective term."""
	rows = frappe.get_all(
		"Insure Policy",
		filters={
			"docstatus": 1,
			"start_date": ("<=", to_date),
			"end_date": (">=", from_date),
			**(extra or {}),
		},
		fields=[
			"name",
			"holder_name",
			"product",
			"line",
			"agent",
			"start_date",
			"end_date",
			"net_premium",
			"status",
			"cancelled_on",
		],
	)
	cancelled = {r.name for r in rows if r.status == "Cancelled" and r.cancelled_on}
	kept = {}
	if cancelled:
		for e in frappe.get_all(
			"Insure Endorsement",
			filters={"policy": ("in", list(cancelled)), "docstatus": 1, "endorsement_type": "Cancellation"},
			fields=["policy", "new_annual_premium"],
		):
			kept[e.policy] = flt(e.new_annual_premium)
	out = []
	for r in rows:
		if r.name in cancelled:
			r.term_end = add_days(r.cancelled_on, -1)
			r.term_premium = kept.get(r.name, flt(r.net_premium))
			if getdate(r.term_end) < getdate(r.start_date):
				continue
		else:
			r.term_end, r.term_premium = r.end_date, flt(r.net_premium)
		out.append(r)
	return out


def earned_in(policy, from_date, to_date) -> float:
	if getdate(policy.term_end) < getdate(from_date):
		return 0.0
	return calc.money(
		policy.term_premium * calc.earned_share(policy.start_date, policy.term_end, from_date, to_date)
	)


def unearned_at(policy, as_on) -> float:
	return calc.unearned_premium(policy.term_premium, policy.start_date, policy.term_end, as_on)
