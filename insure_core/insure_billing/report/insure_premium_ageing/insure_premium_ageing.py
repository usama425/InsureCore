# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.utils import date_diff, flt, nowdate

from insure_core.utils.calculations import ageing_bucket

BUCKETS = ("Not Due", "1-30", "31-60", "61-90", "Over 90")


def execute(filters=None):
	f = frappe._dict(filters or {})
	as_on = f.as_on or nowdate()
	values = {"as_on": as_on}
	condition = ""
	if f.agent:
		condition = " and i.agent = %(agent)s"
		values["agent"] = f.agent
	invoices = frappe.db.sql(
		f"""select i.policyholder, i.holder_name, i.policy, i.due_date, i.outstanding_amount, p.status as policy_status
		from `tabInsure Premium Invoice` i join `tabInsure Policy` p on p.name = i.policy
		where i.docstatus = 1 and i.outstanding_amount > 0 and i.posting_date <= %(as_on)s{condition}""",
		values,
		as_dict=True,
	)
	rows = {}
	for inv in invoices:
		key = inv.policy if f.group_by == "Policy" else inv.policyholder
		row = rows.setdefault(
			key,
			{
				"party": key,
				"holder_name": inv.holder_name,
				"policy_status": inv.policy_status if f.group_by == "Policy" else "",
				**dict.fromkeys(BUCKETS, 0.0),
				"total": 0.0,
				"oldest_days": 0,
			},
		)
		days = date_diff(as_on, inv.due_date)
		row[ageing_bucket(days)] += flt(inv.outstanding_amount)
		row["total"] += flt(inv.outstanding_amount)
		row["oldest_days"] = max(row["oldest_days"], days)
	data = sorted(rows.values(), key=lambda r: -r["oldest_days"])
	party = (
		{
			"fieldname": "party",
			"label": _("Policy"),
			"fieldtype": "Link",
			"options": "Insure Policy",
			"width": 160,
		}
		if f.group_by == "Policy"
		else {
			"fieldname": "party",
			"label": _("Policyholder"),
			"fieldtype": "Link",
			"options": "Insure Policyholder",
			"width": 130,
		}
	)
	columns = [
		party,
		{"fieldname": "holder_name", "label": _("Name"), "fieldtype": "Data", "width": 180},
		*(
			[{"fieldname": "policy_status", "label": _("Policy Status"), "fieldtype": "Data", "width": 100}]
			if f.group_by == "Policy"
			else []
		),
		*[{"fieldname": b, "label": _(b), "fieldtype": "Currency", "width": 110} for b in BUCKETS],
		{"fieldname": "total", "label": _("Total"), "fieldtype": "Currency", "width": 120},
		{"fieldname": "oldest_days", "label": _("Oldest (days)"), "fieldtype": "Int", "width": 100},
	]
	chart = {
		"data": {
			"labels": [_(b) for b in BUCKETS],
			"datasets": [{"name": _("Outstanding"), "values": [sum(r[b] for r in data) for b in BUCKETS]}],
		},
		"type": "bar",
		"colors": ["#e8590c"],
	}
	return columns, data, None, chart
