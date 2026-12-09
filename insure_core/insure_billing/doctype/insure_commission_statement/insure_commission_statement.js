frappe.ui.form.on("Insure Commission Statement", {
	refresh(frm) {
		const d = frm.doc;
		if (d.docstatus === 0 && d.agent && d.from_date && d.to_date) {
			frm.add_custom_button(__("Get Commission"), () => {
				frm.clear_table("lines");
				frm.save();
			});
		}
		if (d.docstatus === 1) {
			frm.add_custom_button(__("Print"), () => window.open(insure_core.print_url(frm.doctype, d.name, "Insure Commission Statement")));
			if (d.status === "Unpaid") {
				frm.add_custom_button(__("Mark Paid"), () =>
					frappe.prompt(
						[
							{ fieldname: "paid_on", fieldtype: "Date", label: __("Paid On"), default: frappe.datetime.get_today(), reqd: 1 },
							{ fieldname: "reference", fieldtype: "Data", label: __("Payment Reference"), reqd: 1 },
						],
						(v) => insure_core.call("mark_statement_paid", { statement: d.name, ...v }).then(() => frm.reload_doc()),
						__("Pay {0}", [insure_core.money(d.payable_amount)])
					)
				).addClass("btn-primary");
			}
		}
	},
});
