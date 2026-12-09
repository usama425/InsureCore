frappe.ui.form.on("Insure Policyholder", {
	refresh(frm) {
		if (frm.is_new()) return;
		frm.add_custom_button(__("New Quote"), () => frappe.new_doc("Insure Quote", { policyholder: frm.doc.name, agent: frm.doc.agent }));
		frm.add_custom_button(__("Policies"), () => frappe.set_route("List", "Insure Policy", { policyholder: frm.doc.name }), __("View"));
		frm.add_custom_button(__("Claims"), () => frappe.set_route("List", "Insure Claim", { policyholder: frm.doc.name }), __("View"));
		frm.add_custom_button(__("Invoices"), () => frappe.set_route("List", "Insure Premium Invoice", { policyholder: frm.doc.name }), __("View"));
		if (!frm.doc.user && frm.doc.email) {
			frm.add_custom_button(__("Invite to Portal"), () =>
				insure_core.call("invite_policyholder", { policyholder: frm.doc.name }).then(() => frm.reload_doc())
			);
		}
		if (frm.doc.blocked) frm.dashboard.set_headline_alert(`<span class="text-danger">${__("Do not insure")}: ${insure_core.e(frm.doc.blocked_reason)}</span>`);
	},
});
