frappe.pages["insurance-cockpit"].on_page_load = (wrapper) => {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Insurance Cockpit"), single_column: true });
	const cockpit = new insure_core.Cockpit(page);
	page.set_primary_action(__("Refresh"), () => cockpit.load(), "refresh");
	page.add_inner_button(__("New Quote"), () => frappe.new_doc("Insure Quote"));
	page.add_inner_button(__("Premium Calculator"), () => frappe.set_route("insure-premium-calculator"));
	page.add_inner_button(__("Claims Board"), () => frappe.set_route("insure-claims-board"));
	frappe.realtime.on("insure_update", frappe.utils.debounce(() => cockpit.load(), 3000));
	wrapper.cockpit = cockpit;
};

frappe.pages["insurance-cockpit"].on_page_show = (wrapper) => wrapper.cockpit && wrapper.cockpit.load();

insure_core.Cockpit = class Cockpit {
	constructor(page) {
		this.page = page;
		this.$root = $('<div class="ic-cockpit"></div>').appendTo(page.main);
	}

	load() {
		insure_core.call("cockpit").then((data) => this.render(data));
	}

	render(data) {
		const k = data.kpis;
		const m = insure_core.money;
		const kpi = insure_core.kpi;
		const ratio = k.loss_ratio_ytd;
		const ratio_color = ratio == null ? "" : ratio > 80 ? "red" : ratio > 60 ? "orange" : "green";
		const url = insure_core.url;
		this.$root.html(`
			<div class="ic-kpis">
				${kpi(__("Policies in force"), k.active_policies, "blue", url("Insure Policy") + "?status=Active")}
				${kpi(__("In grace"), k.in_grace, k.in_grace ? "orange" : "green", url("Insure Policy") + "?status=In%20Grace")}
				${kpi(__("Lapsed (unexpired)"), k.lapsed, k.lapsed ? "red" : "green", url("Insure Policy") + "?status=Lapsed")}
				${kpi(__("Written this month"), m(k.written_mtd), "blue")}
				${kpi(__("Written this year"), m(k.written_ytd), "")}
				${kpi(__("Earned this year"), m(k.earned_ytd), "")}
				${kpi(__("Incurred this year"), m(k.incurred_ytd), "")}
				${kpi(__("Loss ratio this year"), insure_core.pct(ratio), ratio_color, `${insure_core.desk}/query-report/Insure Loss Ratio`)}
				${kpi(__("Premium overdue"), m(k.premium_overdue), flt(k.premium_overdue) ? "orange" : "green", url("Insure Premium Invoice") + "?status=Overdue")}
				${kpi(__("Open claims"), k.open_claims, "blue", `${insure_core.desk}/insure-claims-board`)}
				${kpi(__("Claims reserve"), m(k.claims_reserve), "")}
				${kpi(__("Claims to review"), k.claims_to_review, k.claims_to_review ? "red" : "green", url("Insure Claim") + "?needs_review=1&reviewed=0")}
				${kpi(__("Referrals waiting"), k.open_referrals, k.open_referrals ? "orange" : "green", url("Insure Referral") + "?status=Open")}
				${kpi(__("Renewals in 30 days"), k.renewals_due, "", `${insure_core.desk}/query-report/Insure Renewals Due`)}
			</div>
			<div class="ic-grid-2">
				<div class="ic-panel"><h5>${__("Premium written and claims incurred, 12 months")}</h5><div class="ic-chart-months"></div></div>
				<div class="ic-panel"><h5>${__("Book in force by line")}</h5>${this.lines(data.by_line)}</div>
			</div>
			<div class="ic-grid-2">
				${this.list(__("Referrals waiting for an underwriter"), data.referrals, (r) => [insure_core.link("Insure Referral", r.name, r.quote), insure_core.e(r.holder_name), insure_core.e(r.product), m(r.sum_insured)])}
				${this.list(__("Claims flagged for review"), data.review, (r) => [insure_core.link("Insure Claim", r.name), insure_core.e(r.holder_name), `<span class="text-danger">${r.fraud_score}</span>`, m(r.claimed_amount)])}
			</div>
			<div class="ic-grid-2">
				${this.list(__("Overdue premium"), data.overdue, (r) => [insure_core.link("Insure Premium Invoice", r.name), insure_core.e(r.holder_name), frappe.datetime.str_to_user(r.due_date), m(r.outstanding_amount)])}
				${this.list(__("Renewals due in 30 days"), data.renewals, (r) => [insure_core.link("Insure Policy", r.name), insure_core.e(r.holder_name), frappe.datetime.str_to_user(r.end_date), m(r.net_premium)])}
			</div>
		`);
		if (data.months.length) {
			new frappe.Chart(this.$root.find(".ic-chart-months")[0], {
				type: "bar",
				height: 240,
				colors: ["#1c3d7a", "#e8590c"],
				data: {
					labels: data.months.map((r) => r.label),
					datasets: [
						{ name: __("Written"), values: data.months.map((r) => flt(r.written)) },
						{ name: __("Incurred"), values: data.months.map((r) => flt(r.incurred)) },
					],
				},
				axisOptions: { xIsSeries: 1 },
				tooltipOptions: { formatTooltipY: (v) => insure_core.money(v) },
			});
		}
	}

	lines(rows) {
		if (!rows.length) return `<div class="ic-empty">${__("No policies in force yet.")}</div>`;
		const total = rows.reduce((s, r) => s + flt(r.premium), 0) || 1;
		return `<table class="ic-table">
			<tr><th>${__("Line")}</th><th class="num">${__("Policies")}</th><th class="num">${__("Premium")}</th><th class="num">%</th></tr>
			${rows.map((r) => `<tr><td>${insure_core.e(r.line)}</td><td class="num">${r.policies}</td><td class="num">${insure_core.money(r.premium)}</td><td class="num">${flt((r.premium * 100) / total, 1)}</td></tr>`).join("")}
		</table>`;
	}

	list(title, rows, cells) {
		const body = rows.length
			? `<table class="ic-table">${rows.map((r) => `<tr>${cells(r).map((c, i) => `<td class="${i === 3 ? "num" : ""}">${c}</td>`).join("")}</tr>`).join("")}</table>`
			: `<div class="ic-empty">${__("Nothing here.")}</div>`;
		return `<div class="ic-panel"><h5>${title}</h5>${body}</div>`;
	}
};
