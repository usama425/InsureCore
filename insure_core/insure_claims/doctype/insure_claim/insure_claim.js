frappe.ui.form.on("Insure Claim", {
	setup(frm) {
		frm.set_query("policy", () => ({ filters: { docstatus: 1 } }));
		frm.set_query("adjuster", () => ({ query: "frappe.core.doctype.user.user.user_query", filters: { ignore_user_type: 0 } }));
	},
	onload(frm) {
		frm.trigger("coverage_options");
	},
	policy(frm) {
		frm.set_value("coverage_code", "");
		frm.trigger("coverage_options");
	},
	coverage_options(frm) {
		if (!frm.doc.policy) return;
		frappe.db.get_doc("Insure Policy", frm.doc.policy).then((p) => {
			frm.set_df_property("coverage_code", "options", (p.coverages || []).map((c) => ({ value: c.coverage_code, label: `${c.coverage_code}: ${c.coverage_name}` })));
		});
	},
	refresh(frm) {
		const d = frm.doc;
		if (frm.is_new()) return;
		const act = (action, args = {}) =>
			insure_core.call("claim_action", { claim: d.name, action, ...args }).then((status) => {
				frappe.show_alert({ message: __("Claim is {0}", [__(status)]), indicator: "green" });
				frm.reload_doc();
			});
		const ask = (title, fields, action) => frappe.prompt(fields, (v) => act(action, v), title);
		const reason = { fieldname: "reason", fieldtype: "Small Text", label: __("Reason"), reqd: 1 };
		const notes = { fieldname: "notes", fieldtype: "Small Text", label: __("Notes") };
		const s = d.status;
		if (s === "Reported") frm.add_custom_button(__("Start Assessment"), () => act("start")).addClass("btn-primary");
		if (s === "Under Assessment") frm.add_custom_button(__("Assess"), () => ask(__("Assess"), [notes], "assess")).addClass("btn-primary");
		if (s === "Pending Approval") frm.add_custom_button(__("Approve"), () => ask(__("Approve"), [notes], "approve")).addClass("btn-primary");
		if (["Approved", "Partly Paid"].includes(s)) {
			frm.add_custom_button(__("Pay"), () =>
				frappe.new_doc("Insure Claim Payment", { claim: d.name, payee_name: d.holder_name, amount: flt(d.approved_amount) - flt(d.paid_amount) })
			).addClass("btn-primary");
		}
		if (flt(d.paid_amount)) frm.add_custom_button(__("Recovery"), () => frappe.new_doc("Insure Claim Recovery", { claim: d.name }), __("Create"));
		if (["Reported", "Under Assessment", "Pending Approval", "Approved"].includes(s) && !flt(d.paid_amount)) {
			frm.add_custom_button(__("Reject"), () => ask(__("Reject Claim"), [reason], "reject"), __("Decide"));
			frm.add_custom_button(__("Withdraw"), () => ask(__("Withdraw Claim"), [{ ...reason, reqd: 0 }], "withdraw"), __("Decide"));
		}
		if (["Settled", "Rejected", "Withdrawn", "Partly Paid"].includes(s)) frm.add_custom_button(__("Close"), () => ask(__("Close Claim"), [notes], "close"), __("Decide"));
		if (["Closed", "Rejected", "Settled"].includes(s) && frappe.user.has_role("Insure Manager")) frm.add_custom_button(__("Reopen"), () => ask(__("Reopen Claim"), [notes], "reopen"), __("Decide"));
		if (["Reported", "Under Assessment", "Pending Approval", "Approved", "Partly Paid"].includes(s)) {
			frm.add_custom_button(__("Set Reserve"), () =>
				ask(__("Set Reserve"), [{ fieldname: "amount", fieldtype: "Currency", label: __("Reserve"), default: d.reserve_amount, reqd: 1 }, notes], "reserve"), __("Decide"));
		}
		frm.add_custom_button(__("Reserve History"), () => frappe.set_route("List", "Insure Claim Reserve", { claim: d.name }), __("View"));
		frm.add_custom_button(__("Payments"), () => frappe.set_route("List", "Insure Claim Payment", { claim: d.name }), __("View"));
		if (["Approved", "Partly Paid", "Settled", "Rejected", "Closed"].includes(s)) {
			frm.add_custom_button(__("Claim Letter"), () => window.open(insure_core.print_url(frm.doctype, d.name, "Insure Claim Letter")), __("View"));
		}
		if (d.needs_review && !d.reviewed) frm.dashboard.set_headline_alert(`<span class="text-danger">${__("Fraud score {0}: review the flags before paying.", [d.fraud_score])}</span>`);
		if ((d.check_notes || "").includes("✗")) frm.dashboard.add_comment(insure_core.e(d.check_notes).replace(/\n/g, "<br>"), "red", true);
		if (d.decision_due && ["Reported", "Under Assessment", "Pending Approval"].includes(s) && d.decision_due < frappe.datetime.get_today()) {
			frm.dashboard.add_indicator(__("Decision overdue since {0}", [frappe.datetime.str_to_user(d.decision_due)]), "red");
		}
	},
});
frappe.ui.form.on("Insure Claim Item", {
	claimed(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		if (!row.assessed) frappe.model.set_value(cdt, cdn, "assessed", row.claimed);
	},
});
