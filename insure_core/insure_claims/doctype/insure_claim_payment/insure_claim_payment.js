frappe.ui.form.on("Insure Claim Payment", {
	setup(frm) {
		frm.set_query("claim", () => ({ filters: { status: ["in", ["Approved", "Partly Paid"]] } }));
	},
	refresh(frm) {
		if (frm.doc.claim) frm.add_custom_button(__("Claim"), () => frappe.set_route("Form", "Insure Claim", frm.doc.claim));
	},
});
