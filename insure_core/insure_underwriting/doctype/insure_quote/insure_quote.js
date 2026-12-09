frappe.ui.form.on("Insure Quote", {
	setup(frm) {
		frm.set_query("product", () => ({ filters: { is_active: 1 } }));
		frm.set_query("instalment_plan", () => ({ filters: { is_active: 1 } }));
		frm.set_query("agent", () => ({ filters: { is_active: 1 } }));
	},
	refresh(frm) {
		frm.trigger("show_breakdown");
		if (frm.is_new() || frm.is_dirty()) return;
		const run = (method, args, message) =>
			insure_core.call(method, { quote: frm.doc.name, ...args }).then(() => {
				if (message) frappe.show_alert({ message, indicator: "green" });
				frm.reload_doc();
			});
		const s = frm.doc.status;
		if (s === "Draft") frm.add_custom_button(__("Issue Quote"), () => run("issue_quote", {}, __("Quote issued"))).addClass("btn-primary");
		if (s === "Quoted") frm.add_custom_button(__("Accept"), () => run("accept_quote", {}, __("Accepted"))).addClass("btn-primary");
		if (["Draft", "Referred", "Quoted", "Accepted"].includes(s)) {
			frm.add_custom_button(__("Decline"), () =>
				frappe.prompt({ fieldname: "reason", fieldtype: "Small Text", label: __("Reason") }, (v) => run("decline_quote", { reason: v.reason }), __("Decline Quote"))
			);
		}
		if (s === "Referred") {
			frappe.db.get_value("Insure Referral", { quote: frm.doc.name, status: "Open" }, "name").then((r) => {
				if (r.message && r.message.name) frm.add_custom_button(__("Referral"), () => frappe.set_route("Form", "Insure Referral", r.message.name));
			});
		}
		if (s === "Accepted") {
			frm.add_custom_button(__("Make Policy"), () =>
				insure_core.call("make_policy", { quote: frm.doc.name }).then((name) => frappe.set_route("Form", "Insure Policy", name))
			).addClass("btn-primary");
		}
		if (frm.doc.policy) frm.add_custom_button(__("Policy"), () => frappe.set_route("Form", "Insure Policy", frm.doc.policy));
		if (["Quoted", "Accepted"].includes(s)) frm.add_custom_button(__("Print Quote"), () => window.open(insure_core.print_url(frm.doctype, frm.doc.name, "Insure Quote")));
	},
	show_breakdown(frm) {
		const d = frm.doc;
		if (!flt(d.gross_premium)) return;
		const row = (label, value, cls = "") => `<tr class="${cls}"><td>${label}</td><td>${value}</td></tr>`;
		const notes = (d.rating_notes || "").split("\n").map((n) => `<div class="ic-muted small">${insure_core.e(n)}</div>`).join("");
		frm.dashboard.add_section(
			`<div class="ic-grid-2">
				<table class="ic-breakdown">
					${row(__("Base premium"), insure_core.money(d.base_premium))}
					${row(__("Rating factors"), insure_core.pct(d.factor_loading_percent))}
					${row(__("No-claim discount"), insure_core.pct(d.ncd_percent))}
					${row(__("Underwriter loading"), insure_core.pct(d.underwriter_loading_percent))}
					${row(__("Net premium"), insure_core.money(d.net_premium))}
					${row(__("Policy fee"), insure_core.money(d.policy_fee))}
					${row(__("Premium tax"), insure_core.money(d.premium_tax))}
					${row(__("Total"), insure_core.money(d.gross_premium), "total")}
				</table>
				<div>${notes}${d.referral_reasons ? `<div class="text-warning small mt-2">${insure_core.e(d.referral_reasons)}</div>` : ""}</div>
			</div>`,
			__("Premium")
		);
	},
	product(frm) {
		frm.clear_table("coverages");
		frm.refresh_field("coverages");
	},
});
