frappe.query_reports["Insure Earned Premium"] = {
	filters: [
		{ fieldname: "from_date", label: __("From"), fieldtype: "Date", default: frappe.datetime.year_start(), reqd: 1 },
		{ fieldname: "to_date", label: __("To"), fieldtype: "Date", default: frappe.datetime.get_today(), reqd: 1 },
		{ fieldname: "group_by", label: __("Group By"), fieldtype: "Select", options: "Product\nLine\nPolicy", default: "Product" },
		{ fieldname: "product", label: __("Product"), fieldtype: "Link", options: "Insure Product" },
		{ fieldname: "line", label: __("Line"), fieldtype: "Link", options: "Insure Line" },
	],
};
