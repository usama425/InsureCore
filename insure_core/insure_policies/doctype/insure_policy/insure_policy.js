frappe.ui.form.on("Insure Policy", {
	setup(frm) {
		frm.set_query("quote", () => ({ filters: { status: "Accepted" } }));
	},
	refresh(frm) {
		const d = frm.doc;
		if (d.docstatus !== 1) return;
		frm.add_custom_button(__("Policy Schedule"), () => window.open(insure_core.print_url(frm.doctype, d.name, "Insure Policy Schedule")), __("Print"));
		frm.add_custom_button(__("Certificate"), () => window.open(insure_core.print_url(frm.doctype, d.name, "Insure Certificate")), __("Print"));
		if (["Active", "In Grace", "Lapsed"].includes(d.status)) {
			frm.add_custom_button(__("Endorsement"), () => frappe.new_doc("Insure Endorsement", { policy: d.name }), __("Create"));
			frm.add_custom_button(__("Cancel Policy"), () =>
				frappe.new_doc("Insure Endorsement", { policy: d.name, endorsement_type: "Cancellation" }), __("Create"));
		}
		if (["Active", "In Grace"].includes(d.status)) {
			frm.add_custom_button(__("Claim"), () => frappe.new_doc("Insure Claim", { policy: d.name }), __("Create"));
			if (!d.renewed_by) {
				frm.add_custom_button(__("Renewal Quote"), () =>
					insure_core.call("renew_policy", { policy: d.name }).then((quote) => quote && frappe.set_route("Form", "Insure Quote", quote)), __("Create"));
			}
		}
		if (d.renewed_by) frm.add_custom_button(__("Renewal"), () => frappe.set_route("Form", "Insure Policy", d.renewed_by), __("View"));
		frm.add_custom_button(__("Endorsements"), () => frappe.set_route("List", "Insure Endorsement", { policy: d.name }), __("View"));
		frm.add_custom_button(__("Claims"), () => frappe.set_route("List", "Insure Claim", { policy: d.name }), __("View"));
		frm.add_custom_button(__("Invoices"), () => frappe.set_route("List", "Insure Premium Invoice", { policy: d.name }), __("View"));
		frm.add_custom_button(__("Refresh Status"), () =>
			insure_core.call("refresh_policy", { policy: d.name }).then(() => frm.reload_doc()));
		const color = insure_core.COLORS[d.status] || "gray";
		frm.dashboard.add_indicator(__("Paid up to {0}", [d.paid_to_date ? frappe.datetime.str_to_user(d.paid_to_date) : __("nothing yet")]), d.paid_to_date ? "green" : "orange");
		if (flt(d.outstanding_amount)) frm.dashboard.add_indicator(__("Outstanding {0}", [insure_core.money(d.outstanding_amount)]), "orange");
		if (d.claims_count) frm.dashboard.add_indicator(__("{0} claim(s), loss ratio {1}", [d.claims_count, insure_core.pct(d.loss_ratio)]), color);
	},
});
