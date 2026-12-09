# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.utils import add_days, flt, nowdate


def execute(filters=None):
	f = frappe._dict(filters or {})
	f.from_date = f.from_date or nowdate()
	f.to_date = f.to_date or add_days(nowdate(), 60)
	conditions = {
		"docstatus": 1,
		"end_date": ("between", (f.from_date, f.to_date)),
		"status": ("!=", "Cancelled"),
	}
	for field in ("product", "agent"):
		if f.get(field):
			conditions[field] = f[field]
	policies = frappe.get_list(
		"Insure Policy",
		filters=conditions,
		fields=[
			"name",
			"holder_name",
			"product",
			"agent",
			"end_date",
			"net_premium",
			"status",
			"claims_count",
			"loss_ratio",
			"ncd_percent",
			"renewed_by",
		],
		order_by="end_date asc",
	)
	quotes = {
		q.renewal_of: q
		for q in frappe.get_all(
			"Insure Quote",
			filters={"renewal_of": ("in", [p.name for p in policies] or [""]), "status": ("!=", "Declined")},
			fields=["name", "renewal_of", "status", "net_premium", "ncd_percent"],
			order_by="creation asc",
		)
	}
	data = []
	for p in policies:
		q = quotes.get(p.name)
		data.append(
			{
				**p,
				"quote": q.name if q else None,
				"quote_status": q.status if q else (_("Renewed") if p.renewed_by else _("Not quoted")),
				"renewal_premium": q.net_premium if q else None,
				"new_ncd": q.ncd_percent if q else None,
				"change": round((flt(q.net_premium) - flt(p.net_premium)) * 100 / flt(p.net_premium), 1)
				if q and flt(p.net_premium)
				else None,
			}
		)
	columns = [
		{
			"fieldname": "name",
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
			"width": 130,
		},
		{
			"fieldname": "agent",
			"label": _("Agent"),
			"fieldtype": "Link",
			"options": "Insure Agent",
			"width": 100,
		},
		{"fieldname": "end_date", "label": _("Ends"), "fieldtype": "Date", "width": 95},
		{"fieldname": "status", "label": _("Status"), "fieldtype": "Data", "width": 85},
		{"fieldname": "claims_count", "label": _("Claims"), "fieldtype": "Int", "width": 70},
		{"fieldname": "loss_ratio", "label": _("Loss Ratio %"), "fieldtype": "Percent", "width": 95},
		{"fieldname": "net_premium", "label": _("Expiring Premium"), "fieldtype": "Currency", "width": 125},
		{"fieldname": "ncd_percent", "label": _("NCD %"), "fieldtype": "Percent", "width": 70},
		{
			"fieldname": "quote",
			"label": _("Renewal Quote"),
			"fieldtype": "Link",
			"options": "Insure Quote",
			"width": 140,
		},
		{"fieldname": "quote_status", "label": _("Quote Status"), "fieldtype": "Data", "width": 100},
		{
			"fieldname": "renewal_premium",
			"label": _("Renewal Premium"),
			"fieldtype": "Currency",
			"width": 125,
		},
		{"fieldname": "new_ncd", "label": _("New NCD %"), "fieldtype": "Percent", "width": 85},
		{"fieldname": "change", "label": _("Change %"), "fieldtype": "Float", "width": 85},
	]
	return columns, data
