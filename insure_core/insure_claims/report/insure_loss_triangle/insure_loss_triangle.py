# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

"""Paid claims by accident year and development year, developed to ultimate with the chain ladder.

Each payment (less recoveries) of a claim falls in the development year counted from the year of the
loss: a 2024 loss paid in 2025 is in development year 2. The triangle is cumulated, the volume-weighted
age-to-age factors are taken from it, and each accident year is projected to its ultimate. What is still
to be paid splits into the case reserves the adjusters hold and IBNR: the rest, for losses incurred but
not reported yet and for the reserves' shortfall.
"""

import frappe
from frappe import _
from frappe.utils import cint, flt, getdate, nowdate

from insure_core.utils import calculations as calc


def execute(filters=None):
	f = frappe._dict(filters or {})
	years = min(max(cint(f.years) or 5, 2), 15)
	last = getdate(f.as_on or nowdate()).year
	first = last - years + 1
	condition, values = "", {"first": f"{first}-01-01", "end": f"{last}-12-31"}
	if f.product:
		condition = " and c.product = %(product)s"
		values["product"] = f.product
	movements = frappe.db.sql(
		f"""select year(c.loss_date) as origin, year(m.posting_date) as paid_year, sum(m.amount) as amount
		from (
			select claim, posting_date, amount from `tabInsure Claim Payment` where docstatus = 1
			union all
			select claim, posting_date, -amount from `tabInsure Claim Recovery` where docstatus = 1
		) m join `tabInsure Claim` c on c.name = m.claim
		where c.loss_date between %(first)s and %(end)s and m.posting_date <= %(end)s{condition}
		group by year(c.loss_date), year(m.posting_date)""",
		values,
		as_dict=True,
	)
	incremental = {y: [0.0] * (last - y + 1) for y in range(first, last + 1)}
	for m in movements:
		age = cint(m.paid_year) - cint(m.origin)
		if 0 <= age < len(incremental[cint(m.origin)]):
			incremental[cint(m.origin)][age] += flt(m.amount)
	triangle = {y: calc.cumulative(v) for y, v in incremental.items()}
	result = calc.chain_ladder(triangle)
	case = dict(
		frappe.db.sql(
			f"""select year(c.loss_date), coalesce(sum(c.reserve_amount), 0) from `tabInsure Claim` c
			where c.loss_date between %(first)s and %(end)s{condition} group by year(c.loss_date)""",
			values,
		)
	)
	columns = [{"fieldname": "origin", "label": _("Accident Year"), "fieldtype": "Int", "width": 110}]
	columns += [
		{"fieldname": f"d{k}", "label": _("Dev {0}").format(k + 1), "fieldtype": "Currency", "width": 110}
		for k in range(years)
	]
	columns += [
		{"fieldname": "latest", "label": _("Paid to Date"), "fieldtype": "Currency", "width": 120},
		{
			"fieldname": "cdf",
			"label": _("Factor to Ultimate"),
			"fieldtype": "Float",
			"precision": 4,
			"width": 120,
		},
		{"fieldname": "ultimate", "label": _("Ultimate"), "fieldtype": "Currency", "width": 120},
		{"fieldname": "case_reserve", "label": _("Case Reserves"), "fieldtype": "Currency", "width": 120},
		{"fieldname": "ibnr", "label": _("IBNR"), "fieldtype": "Currency", "width": 120},
	]
	data = []
	for row in result["rows"]:
		values_row = {f"d{k}": v for k, v in enumerate(triangle[row["origin"]])}
		case_reserve = flt(case.get(row["origin"]))
		data.append(
			{
				"origin": row["origin"],
				**values_row,
				"latest": row["latest"],
				"cdf": row["cdf"],
				"ultimate": row["ultimate"],
				"case_reserve": case_reserve,
				"ibnr": calc.money(max(row["reserve"] - case_reserve, 0)),
			}
		)
	message = _("Age-to-age factors: {0}").format(
		", ".join(f"{k + 1}→{k + 2}: {f:.3f}" for k, f in enumerate(result["factors"]))
		or _("not enough history")
	)
	summary = [
		{"label": _("Paid to date"), "value": sum(r["latest"] for r in data), "datatype": "Currency"},
		{
			"label": _("Ultimate"),
			"value": sum(r["ultimate"] for r in data),
			"datatype": "Currency",
			"indicator": "Blue",
		},
		{
			"label": _("Case reserves"),
			"value": sum(r["case_reserve"] for r in data),
			"datatype": "Currency",
			"indicator": "Orange",
		},
		{
			"label": _("IBNR"),
			"value": sum(r["ibnr"] for r in data),
			"datatype": "Currency",
			"indicator": "Red",
		},
	]
	return columns, data, message, None, summary
