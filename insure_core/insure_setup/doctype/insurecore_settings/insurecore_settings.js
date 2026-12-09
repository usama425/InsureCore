frappe.ui.form.on("InsureCore Settings", {
	refresh(frm) {
		frm.add_custom_button(__("Insurance Cockpit"), () => frappe.set_route("insurance-cockpit"));
		frappe.db.count("Insure Product").then((count) => {
			if (count || !frappe.user.has_role(["Insure Manager", "System Manager"])) return;
			frm.add_custom_button(__("Load Demo Data"), () =>
				frappe.confirm(__("Create sample products, policyholders, policies and claims with ten months of history?"), () =>
					frappe.call({ method: "insure_core.api.load_demo", type: "POST", freeze: true, freeze_message: __("Creating demo data…") }).then((r) => {
						const made = r.message || {};
						frappe.msgprint(__("Created {0} policies and {1} claims.", [(made.policies || []).length, (made.claims || []).length]));
						frm.reload_doc();
					})
				)
			);
		});
	},
});
