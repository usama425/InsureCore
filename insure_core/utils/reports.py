"""Figures shared by the cockpit, the digest and the reports."""

import frappe
from frappe.utils import add_days, flt, get_first_day, getdate, nowdate

from insure_core.utils import calculations as calc


def kpis(today=None) -> dict:
	today = getdate(today or nowdate())
	month_start = get_first_day(today)
	year_start = today.replace(month=1, day=1)

	def one(sql, *args):
		return flt(frappe.db.sql(sql, args)[0][0])

	written_mtd = one(
		"""select coalesce(sum(net_premium), 0) from `tabInsure Premium Invoice`
		where docstatus = 1 and posting_date between %s and %s""",
		month_start,
		today,
	)
	written_ytd = one(
		"""select coalesce(sum(net_premium), 0) from `tabInsure Premium Invoice`
		where docstatus = 1 and posting_date between %s and %s""",
		year_start,
		today,
	)
	earned_ytd = 0.0
	for p in frappe.get_all(
		"Insure Policy",
		filters={"docstatus": 1, "end_date": (">=", year_start), "start_date": ("<=", today)},
		fields=["net_premium", "start_date", "end_date"],
	):
		earned_ytd += flt(p.net_premium) * calc.earned_share(p.start_date, p.end_date, year_start, today)
	incurred_ytd = one(
		"""select coalesce(sum(incurred_amount), 0) from `tabInsure Claim`
		where status != 'Withdrawn' and loss_date between %s and %s""",
		year_start,
		today,
	)
	return {
		"active_policies": frappe.db.count(
			"Insure Policy", {"docstatus": 1, "status": ("in", ("Active", "In Grace"))}
		),
		"in_grace": frappe.db.count("Insure Policy", {"docstatus": 1, "status": "In Grace"}),
		"lapsed": frappe.db.count(
			"Insure Policy", {"docstatus": 1, "status": "Lapsed", "end_date": (">=", today)}
		),
		"written_mtd": calc.money(written_mtd),
		"written_ytd": calc.money(written_ytd),
		"earned_ytd": calc.money(earned_ytd),
		"incurred_ytd": calc.money(incurred_ytd),
		"loss_ratio_ytd": calc.loss_ratio(incurred_ytd, earned_ytd),
		"premium_overdue": calc.money(
			one(
				"""select coalesce(sum(outstanding_amount), 0) from `tabInsure Premium Invoice`
				where docstatus = 1 and outstanding_amount > 0 and due_date < %s""",
				today,
			)
		),
		"open_claims": frappe.db.count(
			"Insure Claim",
			{
				"status": (
					"in",
					("Reported", "Under Assessment", "Pending Approval", "Approved", "Partly Paid"),
				)
			},
		),
		"claims_reserve": calc.money(one("select coalesce(sum(reserve_amount), 0) from `tabInsure Claim`")),
		"claims_to_review": frappe.db.count(
			"Insure Claim",
			{"needs_review": 1, "reviewed": 0, "status": ("not in", ("Rejected", "Withdrawn", "Closed"))},
		),
		"open_referrals": frappe.db.count("Insure Referral", {"status": "Open"}),
		"renewals_due": frappe.db.count(
			"Insure Policy",
			{
				"docstatus": 1,
				"status": ("in", ("Active", "In Grace")),
				"end_date": ("between", (today, add_days(today, 30))),
				"renewed_by": ("is", "not set"),
			},
		),
	}


def digest_figures(today=None) -> dict:
	k = kpis(today)

	def money(value):
		return frappe.format(value, "Currency")

	return {
		"Policies in force": k["active_policies"],
		"In grace": k["in_grace"],
		"Premium written this month": money(k["written_mtd"]),
		"Premium overdue": money(k["premium_overdue"]),
		"Open claims": k["open_claims"],
		"Claims reserve": money(k["claims_reserve"]),
		"Claims to review": k["claims_to_review"],
		"Referrals waiting": k["open_referrals"],
		"Renewals due in 30 days": k["renewals_due"],
		"Loss ratio this year": f"{k['loss_ratio_ytd']}%" if k["loss_ratio_ytd"] is not None else "—",
	}
