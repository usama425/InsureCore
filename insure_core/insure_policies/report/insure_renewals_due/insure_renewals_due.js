frappe.query_reports["Insure Renewals Due"] = {
	filters: [
		{ fieldname: "from_date", label: __("Ending From"), fieldtype: "Date", default: frappe.datetime.get_today(), reqd: 1 },
		{ fieldname: "to_date", label: __("Ending To"), fieldtype: "Date", default: frappe.datetime.add_days(frappe.datetime.get_today(), 60), reqd: 1 },
		{ fieldname: "product", label: __("Product"), fieldtype: "Link", options: "Insure Product" },
		{ fieldname: "agent", label: __("Agent"), fieldtype: "Link", options: "Insure Agent" },
	],
	formatter(value, row, column, data, default_formatter) {
		value = default_formatter(value, row, column, data);
		if (column.fieldname === "change" && data && data.change != null) value = `<span class="${data.change > 0 ? "text-danger" : "text-success"}">${value}</span>`;
		if (column.fieldname === "quote_status" && data && !data.quote && !data.renewed_by) value = `<span class="text-warning">${value}</span>`;
		return value;
	},
};
