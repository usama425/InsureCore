frappe.listview_settings["Insure Premium Invoice"] = {
	add_fields: ["status", "outstanding_amount", "due_date"],
	get_indicator(doc) {
		return insure_core.indicator(doc.status);
	},
};
