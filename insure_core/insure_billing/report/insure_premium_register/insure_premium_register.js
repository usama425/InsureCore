frappe.query_reports["Insure Premium Register"] = {
	filters: [
		{ fieldname: "from_date", label: __("From"), fieldtype: "Date", default: frappe.datetime.year_start(), reqd: 1 },
		{ fieldname: "to_date", label: __("To"), fieldtype: "Date", default: frappe.datetime.get_today(), reqd: 1 },
		{ fieldname: "product", label: __("Product"), fieldtype: "Link", options: "Insure Product" },
		{ fieldname: "agent", label: __("Agent"), fieldtype: "Link", options: "Insure Agent" },
		{ fieldname: "policyholder", label: __("Policyholder"), fieldtype: "Link", options: "Insure Policyholder" },
		{ fieldname: "invoice_type", label: __("Type"), fieldtype: "Select", options: "\nInstalment\nEndorsement\nRefund" },
	],
};
