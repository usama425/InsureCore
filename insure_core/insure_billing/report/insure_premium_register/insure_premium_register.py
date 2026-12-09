# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.utils import getdate, nowdate


def execute(filters=None):
	f = frappe._dict(filters or {})
	f.from_date = f.from_date or getdate(nowdate()).replace(month=1, day=1)
	f.to_date = f.to_date or nowdate()
	conditions, values = ["i.docstatus = 1", "i.posting_date between %(from_date)s and %(to_date)s"], dict(f)
	for field in ("product", "agent", "invoice_type", "policyholder"):
		if f.get(field):
			column = "p.product" if field == "product" else f"i.{field}"
			conditions.append(f"{column} = %({field})s")
	data = frappe.db.sql(
		f"""select i.name, i.posting_date, i.due_date, i.invoice_type, i.policy, i.holder_name, p.product, p.line,
			i.agent, i.net_premium, i.policy_fee, i.premium_tax, i.grand_total, i.paid_amount, i.outstanding_amount, i.status
		from `tabInsure Premium Invoice` i join `tabInsure Policy` p on p.name = i.policy
		where {" and ".join(conditions)} order by i.posting_date, i.name""",
		values,
		as_dict=True,
	)
	columns = [
		{
			"fieldname": "name",
			"label": _("Invoice"),
			"fieldtype": "Link",
			"options": "Insure Premium Invoice",
			"width": 150,
		},
		{"fieldname": "posting_date", "label": _("Date"), "fieldtype": "Date", "width": 95},
		{"fieldname": "due_date", "label": _("Due"), "fieldtype": "Date", "width": 95},
		{"fieldname": "invoice_type", "label": _("Type"), "fieldtype": "Data", "width": 100},
		{
			"fieldname": "policy",
			"label": _("Policy"),
			"fieldtype": "Link",
			"options": "Insure Policy",
			"width": 150,
		},
		{"fieldname": "holder_name", "label": _("Policyholder"), "fieldtype": "Data", "width": 170},
		{
			"fieldname": "product",
			"label": _("Product"),
			"fieldtype": "Link",
			"options": "Insure Product",
			"width": 140,
		},
		{
			"fieldname": "agent",
			"label": _("Agent"),
			"fieldtype": "Link",
			"options": "Insure Agent",
			"width": 110,
		},
		{"fieldname": "net_premium", "label": _("Net Premium"), "fieldtype": "Currency", "width": 120},
		{"fieldname": "policy_fee", "label": _("Fee"), "fieldtype": "Currency", "width": 90},
		{"fieldname": "premium_tax", "label": _("Tax"), "fieldtype": "Currency", "width": 100},
		{"fieldname": "grand_total", "label": _("Total"), "fieldtype": "Currency", "width": 120},
		{"fieldname": "paid_amount", "label": _("Paid"), "fieldtype": "Currency", "width": 120},
		{"fieldname": "outstanding_amount", "label": _("Outstanding"), "fieldtype": "Currency", "width": 120},
		{"fieldname": "status", "label": _("Status"), "fieldtype": "Data", "width": 100},
	]
	by_line = {}
	for row in data:
		by_line[row.line] = by_line.get(row.line, 0) + (row.net_premium or 0)
	chart = {
		"data": {
			"labels": list(by_line),
			"datasets": [{"name": _("Net Premium"), "values": list(by_line.values())}],
		},
		"type": "pie",
	}
	summary = [
		{
			"label": _("Net premium"),
			"value": sum(r.net_premium or 0 for r in data),
			"datatype": "Currency",
			"indicator": "Blue",
		},
		{"label": _("Premium tax"), "value": sum(r.premium_tax or 0 for r in data), "datatype": "Currency"},
		{
			"label": _("Outstanding"),
			"value": sum(max(r.outstanding_amount or 0, 0) for r in data),
			"datatype": "Currency",
			"indicator": "Orange",
		},
	]
	return columns, data, None, chart, summary
