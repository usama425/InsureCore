# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.utils import flt, getdate, nowdate

from insure_core.utils import calculations as calc
from insure_core.utils import earned


def execute(filters=None):
	f = frappe._dict(filters or {})
	f.from_date = f.from_date or getdate(nowdate()).replace(month=1, day=1)
	f.to_date = f.to_date or nowdate()
	field = "line" if f.group_by == "Line" else "product"
	rows = {}

	def row(key):
		return rows.setdefault(
			key,
			{
				"key": key,
				"earned": 0.0,
				"claims": 0,
				"paid": 0.0,
				"reserve": 0.0,
				"recovered": 0.0,
				"incurred": 0.0,
			},
		)

	for p in earned.policies_in(f.from_date, f.to_date):
		row(p[field])["earned"] += earned.earned_in(p, f.from_date, f.to_date)
	for c in frappe.db.sql(
		f"""select p.{field} as k, count(*) as claims, coalesce(sum(c.paid_amount), 0) as paid,
			coalesce(sum(c.reserve_amount), 0) as reserve, coalesce(sum(c.recovered_amount), 0) as recovered,
			coalesce(sum(c.incurred_amount), 0) as incurred
		from `tabInsure Claim` c join `tabInsure Policy` p on p.name = c.policy
		where c.status != 'Withdrawn' and c.loss_date between %s and %s group by p.{field}""",
		(f.from_date, f.to_date),
		as_dict=True,
	):
		r = row(c.k)
		r.update({k: flt(c[k]) for k in ("paid", "reserve", "recovered", "incurred")})
		r["claims"] = c.claims
	data = []
	for key in sorted(rows):
		r = rows[key]
		r["earned"] = calc.money(r["earned"])
		r["loss_ratio"] = calc.loss_ratio(r["incurred"], r["earned"])
		data.append(r)
	total_earned = sum(r["earned"] for r in data)
	total_incurred = sum(r["incurred"] for r in data)
	columns = [
		{
			"fieldname": "key",
			"label": _("Line") if field == "line" else _("Product"),
			"fieldtype": "Link",
			"options": "Insure Line" if field == "line" else "Insure Product",
			"width": 180,
		},
		{"fieldname": "earned", "label": _("Earned Premium"), "fieldtype": "Currency", "width": 140},
		{"fieldname": "claims", "label": _("Claims"), "fieldtype": "Int", "width": 80},
		{"fieldname": "paid", "label": _("Paid"), "fieldtype": "Currency", "width": 120},
		{"fieldname": "reserve", "label": _("Outstanding Reserve"), "fieldtype": "Currency", "width": 140},
		{"fieldname": "recovered", "label": _("Recovered"), "fieldtype": "Currency", "width": 110},
		{"fieldname": "incurred", "label": _("Incurred"), "fieldtype": "Currency", "width": 130},
		{"fieldname": "loss_ratio", "label": _("Loss Ratio %"), "fieldtype": "Percent", "width": 110},
	]
	chart = {
		"data": {
			"labels": [r["key"] for r in data],
			"datasets": [
				{"name": _("Earned"), "values": [r["earned"] for r in data]},
				{"name": _("Incurred"), "values": [r["incurred"] for r in data]},
			],
		},
		"type": "bar",
		"colors": ["#1c3d7a", "#e8590c"],
	}
	summary = [
		{"label": _("Earned premium"), "value": total_earned, "datatype": "Currency", "indicator": "Blue"},
		{"label": _("Claims incurred"), "value": total_incurred, "datatype": "Currency", "indicator": "Red"},
		{
			"label": _("Loss ratio"),
			"value": calc.loss_ratio(total_incurred, total_earned) or 0,
			"datatype": "Percent",
			"indicator": "Orange",
		},
	]
	return (
		columns,
		data,
		_("Claims are counted by loss date; incurred = paid + outstanding reserve - recoveries."),
		chart,
		summary,
	)
