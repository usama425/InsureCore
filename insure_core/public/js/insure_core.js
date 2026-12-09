frappe.provide("insure_core");

// where the desk lives: /desk from Frappe v16, /app before
insure_core.desk = "/desk";

insure_core.COLORS = {
	Draft: "gray",
	Referred: "orange",
	Quoted: "blue",
	Accepted: "green",
	Declined: "red",
	Expired: "gray",
	Converted: "green",
	Open: "orange",
	Approved: "green",
	Active: "green",
	"In Grace": "orange",
	Lapsed: "red",
	Cancelled: "red",
	Renewed: "blue",
	Unpaid: "orange",
	"Partly Paid": "yellow",
	Paid: "green",
	Overdue: "red",
	"Refund Due": "purple",
	Refunded: "gray",
	"Not Invoiced": "gray",
	Earned: "blue",
	"In Statement": "purple",
	Reported: "blue",
	"Under Assessment": "orange",
	"Pending Approval": "purple",
	Settled: "green",
	Rejected: "red",
	Withdrawn: "gray",
	Closed: "gray",
};

insure_core.e = (value) => frappe.utils.escape_html(value == null ? "" : String(value));

insure_core.call = (method, args) => frappe.xcall(`insure_core.api.${method}`, args || {});

insure_core.money = (value) => format_currency(flt(value), frappe.boot.sysdefaults.currency);

insure_core.pct = (value) => (value == null ? "—" : `${flt(value, 1)}%`);

insure_core.pill = (text, color) =>
	`<span class="indicator-pill ${color || insure_core.COLORS[text] || "gray"}">${insure_core.e(__(text))}</span>`;

insure_core.indicator = (status, field = "status") => [__(status), insure_core.COLORS[status] || "gray", `${field},=,${status}`];

insure_core.url = (doctype, name) => `${insure_core.desk}/${frappe.router.slug(doctype)}${name ? "/" + encodeURIComponent(name) : ""}`;

insure_core.link = (doctype, name, label) => `<a href="${insure_core.url(doctype, name)}">${insure_core.e(label || name)}</a>`;

insure_core.print_url = (doctype, name, format) =>
	`/printview?doctype=${encodeURIComponent(doctype)}&name=${encodeURIComponent(name)}&format=${encodeURIComponent(format)}&no_letterhead=1`;

insure_core.kpi = (label, value, color, href) => `
	<a class="ic-kpi ${color || ""}" ${href ? `href="${href}"` : ""}>
		<div class="ic-kpi-value">${value}</div>
		<div class="ic-kpi-label">${insure_core.e(label)}</div>
	</a>`;
