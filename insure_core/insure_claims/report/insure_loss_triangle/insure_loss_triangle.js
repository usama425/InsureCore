frappe.query_reports["Insure Loss Triangle"] = {
	filters: [
		{ fieldname: "as_on", label: __("As On"), fieldtype: "Date", default: frappe.datetime.get_today(), reqd: 1 },
		{ fieldname: "years", label: __("Accident Years"), fieldtype: "Int", default: 5 },
		{ fieldname: "product", label: __("Product"), fieldtype: "Link", options: "Insure Product" },
	],
};
