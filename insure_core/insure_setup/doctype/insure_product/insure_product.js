frappe.ui.form.on("Insure Product", {
	refresh(frm) {
		if (!frm.is_new()) {
			frm.add_custom_button(__("Try a Quote"), () => frappe.set_route("insure-premium-calculator", { product: frm.doc.name }));
			frm.add_custom_button(__("Policies"), () => frappe.set_route("List", "Insure Policy", { product: frm.doc.name }));
		}
	},
});
