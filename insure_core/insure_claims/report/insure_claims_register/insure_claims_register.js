frappe.query_reports["Insure Claims Register"] = {
	filters: [
		{ fieldname: "from_date", label: __("From"), fieldtype: "Date", default: frappe.datetime.year_start(), reqd: 1 },
		{ fieldname: "to_date", label: __("To"), fieldtype: "Date", default: frappe.datetime.get_today(), reqd: 1 },
		{ fieldname: "date_basis", label: __("Dates Of"), fieldtype: "Select", options: "Loss\nReported", default: "Loss" },
		{ fieldname: "status", label: __("Status"), fieldtype: "Select", options: "\nReported\nUnder Assessment\nPending Approval\nApproved\nPartly Paid\nSettled\nRejected\nWithdrawn\nClosed" },
		{ fieldname: "product", label: __("Product"), fieldtype: "Link", options: "Insure Product" },
		{ fieldname: "adjuster", label: __("Adjuster"), fieldtype: "Link", options: "User" },
		{ fieldname: "flagged", label: __("Flagged for Review"), fieldtype: "Check" },
	],
	formatter(value, row, column, data, default_formatter) {
		value = default_formatter(value, row, column, data);
		if (column.fieldname === "fraud_score" && data && data.fraud_score >= 50) value = `<span class="text-danger">${value}</span>`;
		return value;
	},
};
