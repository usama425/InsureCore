# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.utils import flt, getdate, nowdate

from insure_core.utils.calculations import earned_share, loss_ratio


def execute(filters=None):
	f = frappe._dict(filters or {})
	f.from_date = f.from_date or getdate(nowdate()).replace(month=1, day=1)
	f.to_date = f.to_date or nowdate()
	agents = frappe.get_list(
		"Insure Agent",
		filters={"name": f.agent} if f.agent else {},
		fields=["name", "agent_name", "agent_type"],
		order_by="agent_name asc",
	)
	data = []
	for agent in agents:
		new, renewals = frappe.db.sql(
			"""select coalesce(sum(case when is_renewal = 0 then 1 else 0 end), 0), coalesce(sum(is_renewal), 0)
			from `tabInsure Policy` where agent = %s and docstatus = 1 and issue_date between %s and %s""",
			(agent.name, f.from_date, f.to_date),
		)[0]
		written = frappe.db.sql(
			"""select coalesce(sum(net_premium), 0) from `tabInsure Premium Invoice`
			where agent = %s and docstatus = 1 and posting_date between %s and %s""",
			(agent.name, f.from_date, f.to_date),
		)[0][0]
		commission = dict(
			frappe.db.sql(
				"""select status, coalesce(sum(amount), 0) from `tabInsure Commission`
				where agent = %s and status != 'Cancelled' and posting_date between %s and %s group by status""",
				(agent.name, f.from_date, f.to_date),
			)
		)
		earned = 0.0
		for p in frappe.get_all(
			"Insure Policy",
			filters={
				"agent": agent.name,
				"docstatus": 1,
				"start_date": ("<=", f.to_date),
				"end_date": (">=", f.from_date),
			},
			fields=["net_premium", "start_date", "end_date"],
		):
			earned += flt(p.net_premium) * earned_share(p.start_date, p.end_date, f.from_date, f.to_date)
		incurred = frappe.db.sql(
			"""select coalesce(sum(incurred_amount), 0) from `tabInsure Claim`
			where agent = %s and status != 'Withdrawn' and loss_date between %s and %s""",
			(agent.name, f.from_date, f.to_date),
		)[0][0]
		if not (new or renewals or written or commission):
			continue
		data.append(
			{
				"agent": agent.name,
				"agent_name": agent.agent_name,
				"agent_type": agent.agent_type,
				"new_policies": new,
				"renewals": renewals,
				"written": flt(written),
				"commission": sum(flt(v) for v in commission.values()),
				"commission_paid": flt(commission.get("Paid")),
				"earned": flt(earned, 2),
				"incurred": flt(incurred),
				"loss_ratio": loss_ratio(incurred, earned),
			}
		)
	columns = [
		{
			"fieldname": "agent",
			"label": _("Agent"),
			"fieldtype": "Link",
			"options": "Insure Agent",
			"width": 110,
		},
		{"fieldname": "agent_name", "label": _("Name"), "fieldtype": "Data", "width": 170},
		{"fieldname": "agent_type", "label": _("Type"), "fieldtype": "Data", "width": 100},
		{"fieldname": "new_policies", "label": _("New Policies"), "fieldtype": "Int", "width": 100},
		{"fieldname": "renewals", "label": _("Renewals"), "fieldtype": "Int", "width": 90},
		{"fieldname": "written", "label": _("Premium Written"), "fieldtype": "Currency", "width": 130},
		{"fieldname": "commission", "label": _("Commission"), "fieldtype": "Currency", "width": 120},
		{
			"fieldname": "commission_paid",
			"label": _("Commission Paid"),
			"fieldtype": "Currency",
			"width": 120,
		},
		{"fieldname": "earned", "label": _("Earned Premium"), "fieldtype": "Currency", "width": 130},
		{"fieldname": "incurred", "label": _("Claims Incurred"), "fieldtype": "Currency", "width": 130},
		{"fieldname": "loss_ratio", "label": _("Loss Ratio %"), "fieldtype": "Percent", "width": 100},
	]
	chart = {
		"data": {
			"labels": [r["agent_name"] for r in data],
			"datasets": [{"name": _("Premium Written"), "values": [r["written"] for r in data]}],
		},
		"type": "bar",
	}
	return columns, data, None, chart
