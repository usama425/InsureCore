frappe.ui.form.on("Insure Endorsement", {
	setup(frm) {
		frm.set_query("policy", () => ({ filters: { docstatus: 1, status: ["in", ["Active", "In Grace", "Lapsed"]] } }));
	},
	refresh(frm) {
		if (frm.doc.premium_invoice) frm.add_custom_button(__("Premium Invoice"), () => frappe.set_route("Form", "Insure Premium Invoice", frm.doc.premium_invoice));
		frm.add_custom_button(__("Policy"), () => frappe.set_route("Form", "Insure Policy", frm.doc.policy));
		frm.trigger("coverage_options");
	},
	policy(frm) {
		frm.trigger("coverage_options");
	},
	coverage_options(frm) {
		if (!frm.doc.product) return;
		frappe.db.get_doc("Insure Product", frm.doc.product).then((p) => {
			frm.fields_dict.coverages.grid.update_docfield_property("coverage_code", "options", p.coverages.map((c) => c.coverage_code));
		});
	},
	endorsement_type(frm) {
		if (frm.doc.endorsement_type === "Change Risk Items" && !(frm.doc.risk_items || []).length && frm.doc.policy) {
			frappe.db.get_doc("Insure Policy", frm.doc.policy).then((p) => {
				(p.risk_items || []).forEach((r) => {
					const row = frm.add_child("risk_items");
					["item_type", "description", "identifier", "year_made", "value", "details"].forEach((f) => (row[f] = r[f]));
				});
				frm.refresh_field("risk_items");
			});
		}
	},
});
