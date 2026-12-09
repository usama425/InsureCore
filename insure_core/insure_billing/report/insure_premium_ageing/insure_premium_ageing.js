frappe.query_reports["Insure Premium Ageing"] = {
	filters: [
		{ fieldname: "as_on", label: __("As On"), fieldtype: "Date", default: frappe.datetime.get_today(), reqd: 1 },
		{ fieldname: "group_by", label: __("Group By"), fieldtype: "Select", options: "Policyholder\nPolicy", default: "Policyholder" },
		{ fieldname: "agent", label: __("Agent"), fieldtype: "Link", options: "Insure Agent" },
	],
};
