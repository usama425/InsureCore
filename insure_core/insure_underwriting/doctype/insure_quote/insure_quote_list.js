frappe.listview_settings["Insure Quote"] = {
	add_fields: ["status", "valid_till"],
	get_indicator(doc) {
		return insure_core.indicator(doc.status);
	},
};
