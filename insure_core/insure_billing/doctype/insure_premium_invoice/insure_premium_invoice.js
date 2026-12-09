frappe.ui.form.on("Insure Premium Invoice", {
	refresh(frm) {
		const d = frm.doc;
		if (d.docstatus !== 1) return;
		frm.add_custom_button(__("Print"), () => window.open(insure_core.print_url(frm.doctype, d.name, "Insure Premium Invoice")));
		if (flt(d.outstanding_amount) > 0) {
			frm.add_custom_button(__("Receive Payment"), () =>
				frappe.new_doc("Insure Premium Receipt", { policyholder: d.policyholder }, (receipt) => {
					receipt.amount = d.outstanding_amount;
					const row = frappe.model.add_child(receipt, "allocations");
					Object.assign(row, { invoice: d.name, policy: d.policy, due_date: d.due_date, outstanding: d.outstanding_amount, allocated_amount: d.outstanding_amount });
				})
			).addClass("btn-primary");
		}
		if (flt(d.outstanding_amount) < 0) {
			frm.add_custom_button(__("Mark Refunded"), () =>
				frappe.prompt(
					[
						{ fieldname: "refunded_on", fieldtype: "Date", label: __("Paid Out On"), default: frappe.datetime.get_today(), reqd: 1 },
						{ fieldname: "reference", fieldtype: "Data", label: __("Payment Reference"), reqd: 1 },
					],
					(v) => insure_core.call("mark_refunded", { invoice: d.name, ...v }).then(() => frm.reload_doc()),
					__("Refund {0}", [insure_core.money(-d.outstanding_amount)])
				)
			);
		}
		frm.add_custom_button(__("Policy"), () => frappe.set_route("Form", "Insure Policy", d.policy));
		["journal_entry", "refund_journal_entry"].forEach((field) => {
			if (d[field]) frm.add_custom_button(__("Journal Entry"), () => frappe.set_route("Form", "Journal Entry", d[field]), __("Accounts"));
		});
	},
});
