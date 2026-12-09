frappe.ui.form.on("Insure Referral", {
	refresh(frm) {
		frm.add_custom_button(__("Quote"), () => frappe.set_route("Form", "Insure Quote", frm.doc.quote));
		if (frm.doc.status !== "Open" || frm.is_new()) return;
		const decide = (decision) => {
			const fields = [{ fieldname: "notes", fieldtype: "Small Text", label: __("Decision Notes"), reqd: decision === "Declined" }];
			if (decision === "Approved") {
				fields.unshift(
					{ fieldname: "loading", fieldtype: "Percent", label: __("Extra Loading %"), default: frm.doc.loading_percent },
					{ fieldname: "conditions", fieldtype: "Small Text", label: __("Special Conditions"), default: frm.doc.special_conditions }
				);
			}
			frappe.prompt(fields, (v) =>
				insure_core.call("decide_referral", { referral: frm.doc.name, decision, ...v }).then((status) => {
					frappe.show_alert({ message: __("Quote is now {0}", [__(status)]), indicator: "green" });
					frm.reload_doc();
				}), decision === "Approved" ? __("Approve") : __("Decline"));
		};
		frm.add_custom_button(__("Approve"), () => decide("Approved")).addClass("btn-primary");
		frm.add_custom_button(__("Decline"), () => decide("Declined"));
	},
});
