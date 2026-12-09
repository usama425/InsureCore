frappe.ui.form.on("Insure Premium Receipt", {
	setup(frm) {
		frm.set_query("invoice", "allocations", () => ({
			filters: { policyholder: frm.doc.policyholder, docstatus: 1, outstanding_amount: ["!=", 0] },
		}));
	},
	refresh(frm) {
		if (frm.doc.docstatus === 0 && frm.doc.policyholder) {
			frm.add_custom_button(__("Get Outstanding Invoices"), () => frm.trigger("get_outstanding"));
		}
		if (frm.doc.docstatus === 1) frm.add_custom_button(__("Print"), () => window.open(insure_core.print_url(frm.doctype, frm.doc.name, "Insure Premium Receipt")));
	},
	get_outstanding(frm) {
		insure_core.call("outstanding_invoices", { policyholder: frm.doc.policyholder }).then((rows) => {
			frm.clear_table("allocations");
			let left = flt(frm.doc.amount) || Infinity;
			rows.forEach((r) => {
				const take = Math.min(left, flt(r.outstanding_amount));
				if (take <= 0) return;
				frm.add_child("allocations", { invoice: r.name, policy: r.policy, due_date: r.due_date, outstanding: r.outstanding_amount, allocated_amount: take });
				left -= take;
			});
			frm.refresh_field("allocations");
			if (!rows.length) frappe.msgprint(__("Nothing is outstanding."));
		});
	},
});
frappe.ui.form.on("Insure Receipt Allocation", {
	allocated_amount(frm) {
		const total = (frm.doc.allocations || []).reduce((sum, r) => sum + flt(r.allocated_amount), 0);
		frm.set_value("allocated_amount", total);
	},
});
