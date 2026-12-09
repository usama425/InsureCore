frappe.listview_settings["Insure Policy"] = {
	add_fields: ["status", "end_date"],
	has_indicator_for_draft: 1,
	get_indicator(doc) {
		return insure_core.indicator(doc.status);
	},
};
