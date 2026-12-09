frappe.listview_settings["Insure Claim"] = {
	add_fields: ["status", "needs_review", "decision_due"],
	get_indicator(doc) {
		if (doc.needs_review && ["Reported", "Under Assessment", "Pending Approval"].includes(doc.status)) return [__("Review"), "red", "needs_review,=,1"];
		return insure_core.indicator(doc.status);
	},
};
