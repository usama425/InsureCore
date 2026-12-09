# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.utils import date_diff, getdate, nowdate


def execute(filters=None):
	f = frappe._dict(filters or {})
	f.from_date = f.from_date or getdate(nowdate()).replace(month=1, day=1)
	f.to_date = f.to_date or nowdate()
	date_field = "reported_on" if f.date_basis == "Reported" else "loss_date"
	conditions = {date_field: ("between", (f.from_date, f.to_date))}
	for field in ("status", "product", "adjuster", "coverage_code"):
		if f.get(field):
			conditions[field] = f[field]
	if f.flagged:
		conditions["needs_review"] = 1
	data = frappe.get_list(
		"Insure Claim",
		filters=conditions,
		fields=[
			"name",
			"policy",
			"holder_name",
			"product",
			"coverage_name",
			"loss_date",
			"reported_on",
			"status",
			"adjuster",
			"claimed_amount",
			"approved_amount",
			"paid_amount",
			"reserve_amount",
			"recovered_amount",
			"incurred_amount",
			"fraud_score",
			"approved_on",
		],
		order_by=f"{date_field} asc",
	)
	for row in data:
		end = row.approved_on or (
			nowdate() if row.status in ("Reported", "Under Assessment", "Pending Approval") else None
		)
		row.days_open = date_diff(end, row.reported_on) if end else None
	columns = [
		{
			"fieldname": "name",
			"label": _("Claim"),
			"fieldtype": "Link",
			"options": "Insure Claim",
			"width": 150,
		},
		{
			"fieldname": "policy",
			"label": _("Policy"),
			"fieldtype": "Link",
			"options": "Insure Policy",
			"width": 150,
		},
		{"fieldname": "holder_name", "label": _("Policyholder"), "fieldtype": "Data", "width": 160},
		{
			"fieldname": "product",
			"label": _("Product"),
			"fieldtype": "Link",
			"options": "Insure Product",
			"width": 120,
		},
		{"fieldname": "coverage_name", "label": _("Coverage"), "fieldtype": "Data", "width": 130},
		{"fieldname": "loss_date", "label": _("Loss"), "fieldtype": "Date", "width": 95},
		{"fieldname": "reported_on", "label": _("Reported"), "fieldtype": "Date", "width": 95},
		{"fieldname": "status", "label": _("Status"), "fieldtype": "Data", "width": 115},
		{
			"fieldname": "adjuster",
			"label": _("Adjuster"),
			"fieldtype": "Link",
			"options": "User",
			"width": 130,
		},
		{"fieldname": "claimed_amount", "label": _("Claimed"), "fieldtype": "Currency", "width": 110},
		{"fieldname": "approved_amount", "label": _("Settlement"), "fieldtype": "Currency", "width": 110},
		{"fieldname": "paid_amount", "label": _("Paid"), "fieldtype": "Currency", "width": 110},
		{"fieldname": "reserve_amount", "label": _("Reserve"), "fieldtype": "Currency", "width": 110},
		{"fieldname": "recovered_amount", "label": _("Recovered"), "fieldtype": "Currency", "width": 110},
		{"fieldname": "incurred_amount", "label": _("Incurred"), "fieldtype": "Currency", "width": 110},
		{"fieldname": "fraud_score", "label": _("Fraud Score"), "fieldtype": "Int", "width": 90},
		{"fieldname": "days_open", "label": _("Days to Decision"), "fieldtype": "Int", "width": 110},
	]
	statuses = {}
	for row in data:
		statuses[row.status] = statuses.get(row.status, 0) + 1
	chart = {
		"data": {
			"labels": [_(s) for s in statuses],
			"datasets": [{"name": _("Claims"), "values": list(statuses.values())}],
		},
		"type": "donut",
	}
	decided = [r.days_open for r in data if r.approved_on and r.days_open is not None]
	summary = [
		{"label": _("Claims"), "value": len(data), "datatype": "Int"},
		{
			"label": _("Incurred"),
			"value": sum(r.incurred_amount or 0 for r in data),
			"datatype": "Currency",
			"indicator": "Red",
		},
		{
			"label": _("Outstanding reserve"),
			"value": sum(r.reserve_amount or 0 for r in data),
			"datatype": "Currency",
			"indicator": "Orange",
		},
		{
			"label": _("Average days to decision"),
			"value": round(sum(decided) / len(decided), 1) if decided else 0,
			"datatype": "Float",
		},
	]
	return columns, data, None, chart, summary
