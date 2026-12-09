frappe.ui.form.on("Insure Agent", {
	setup(frm) {
		frm.set_query("user", () => ({ filters: { user_type: "System User", enabled: 1 } }));
	},
	refresh(frm) {
		if (frm.is_new()) return;
		frm.add_custom_button(__("Policies"), () => frappe.set_route("List", "Insure Policy", { agent: frm.doc.name }), __("View"));
		frm.add_custom_button(__("Commission"), () => frappe.set_route("List", "Insure Commission", { agent: frm.doc.name }), __("View"));
		frm.add_custom_button(__("Production Report"), () => frappe.set_route("query-report", "Insure Agent Production", { agent: frm.doc.name }), __("View"));
		if (frm.doc.licence_expiry && frappe.datetime.get_diff(frm.doc.licence_expiry, frappe.datetime.get_today()) < 30) {
			frm.dashboard.set_headline_alert(`<span class="text-warning">${__("The licence expires on {0}.", [frappe.datetime.str_to_user(frm.doc.licence_expiry)])}</span>`);
		}
	},
});
