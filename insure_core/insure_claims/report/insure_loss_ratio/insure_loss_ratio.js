frappe.query_reports["Insure Loss Ratio"] = {
	filters: [
		{ fieldname: "from_date", label: __("From"), fieldtype: "Date", default: frappe.datetime.year_start(), reqd: 1 },
		{ fieldname: "to_date", label: __("To"), fieldtype: "Date", default: frappe.datetime.get_today(), reqd: 1 },
		{ fieldname: "group_by", label: __("Group By"), fieldtype: "Select", options: "Product\nLine", default: "Product" },
	],
	formatter(value, row, column, data, default_formatter) {
		value = default_formatter(value, row, column, data);
		if (column.fieldname === "loss_ratio" && data && data.loss_ratio != null) {
			const cls = data.loss_ratio > 80 ? "text-danger" : data.loss_ratio > 60 ? "text-warning" : "text-success";
			value = `<span class="${cls}">${value}</span>`;
		}
		return value;
	},
};
