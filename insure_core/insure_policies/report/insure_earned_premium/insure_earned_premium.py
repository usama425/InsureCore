# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.utils import flt, getdate, nowdate

from insure_core.utils import earned


def execute(filters=None):
	f = frappe._dict(filters or {})
	f.from_date = f.from_date or getdate(nowdate()).replace(month=1, day=1)
	f.to_date = f.to_date or nowdate()
	group = f.group_by or "Product"
	extra = {k: f[k] for k in ("product", "line") if f.get(k)}
	groups = {}
	for p in earned.policies_in(f.from_date, f.to_date, extra):
		key = {"Policy": p.name, "Product": p.product, "Line": p.line}[group]
		row = groups.setdefault(
			key,
			{
				"key": key,
				"holder_name": p.holder_name if group == "Policy" else "",
				"policies": 0,
				"term_premium": 0.0,
				"earned": 0.0,
				"unearned": 0.0,
			},
		)
		row["policies"] += 1
		row["term_premium"] += p.term_premium
		row["earned"] += earned.earned_in(p, f.from_date, f.to_date)
		row["unearned"] += earned.unearned_at(p, f.to_date)
	written = dict(
		frappe.db.sql(
			f"""select {"i.policy" if group == "Policy" else "p." + group.lower()}, coalesce(sum(i.net_premium), 0)
			from `tabInsure Premium Invoice` i join `tabInsure Policy` p on p.name = i.policy
			where i.docstatus = 1 and i.posting_date between %s and %s group by 1""",
			(f.from_date, f.to_date),
		)
	)
	data = []
	for key, row in sorted(groups.items()):
		row["written"] = flt(written.get(key))
		data.append({k: (flt(v, 2) if isinstance(v, float) else v) for k, v in row.items()})
	key_column = {
		"Policy": {
			"fieldname": "key",
			"label": _("Policy"),
			"fieldtype": "Link",
			"options": "Insure Policy",
			"width": 160,
		},
		"Product": {
			"fieldname": "key",
			"label": _("Product"),
			"fieldtype": "Link",
			"options": "Insure Product",
			"width": 180,
		},
		"Line": {
			"fieldname": "key",
			"label": _("Line"),
			"fieldtype": "Link",
			"options": "Insure Line",
			"width": 160,
		},
	}[group]
	columns = [
		key_column,
		*(
			[{"fieldname": "holder_name", "label": _("Policyholder"), "fieldtype": "Data", "width": 170}]
			if group == "Policy"
			else []
		),
		{"fieldname": "policies", "label": _("Policies"), "fieldtype": "Int", "width": 80},
		{"fieldname": "term_premium", "label": _("Term Premium"), "fieldtype": "Currency", "width": 130},
		{"fieldname": "written", "label": _("Written in Period"), "fieldtype": "Currency", "width": 140},
		{"fieldname": "earned", "label": _("Earned in Period"), "fieldtype": "Currency", "width": 140},
		{"fieldname": "unearned", "label": _("Unearned at End (UPR)"), "fieldtype": "Currency", "width": 160},
	]
	summary = [
		{
			"label": _("Written"),
			"value": sum(r["written"] for r in data),
			"datatype": "Currency",
			"indicator": "Blue",
		},
		{
			"label": _("Earned"),
			"value": sum(r["earned"] for r in data),
			"datatype": "Currency",
			"indicator": "Green",
		},
		{
			"label": _("Unearned premium reserve"),
			"value": sum(r["unearned"] for r in data),
			"datatype": "Currency",
			"indicator": "Orange",
		},
	]
	return (
		columns,
		data,
		_("Earned premium uses the 1/365th method; the reserve is the premium for cover after the end date."),
		None,
		summary,
	)
