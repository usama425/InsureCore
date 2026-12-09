frappe.pages["insure-premium-calculator"].on_page_load = (wrapper) => {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Premium Calculator"), single_column: true });
	wrapper.calculator = new insure_core.PremiumCalculator(page);
};

frappe.pages["insure-premium-calculator"].on_page_show = (wrapper) => {
	const product = frappe.route_options && frappe.route_options.product;
	if (product && wrapper.calculator) {
		wrapper.calculator.form.set_value("product", product);
		frappe.route_options = null;
	}
};

insure_core.PremiumCalculator = class PremiumCalculator {
	constructor(page) {
		this.page = page;
		const $form = $('<div class="ic-panel"></div>').appendTo(page.main);
		this.$result = $('<div></div>').appendTo(page.main);
		const go = frappe.utils.debounce(() => this.calculate(), 400);
		this.form = new frappe.ui.FieldGroup({
			parent: $form,
			fields: [
				{ fieldname: "product", fieldtype: "Link", options: "Insure Product", label: __("Product"), reqd: 1, get_query: () => ({ filters: { is_active: 1 } }), change: () => this.load_product() },
				{ fieldname: "sum_insured", fieldtype: "Currency", label: __("Sum Insured"), reqd: 1, change: go },
				{ fieldname: "start_date", fieldtype: "Date", label: __("Cover Starts"), default: frappe.datetime.get_today(), change: go },
				{ fieldtype: "Column Break" },
				{ fieldname: "insured_age", fieldtype: "Int", label: __("Insured Age"), change: go },
				{ fieldname: "risk_year", fieldtype: "Int", label: __("Year Made / Built"), change: go },
				{ fieldname: "zone", fieldtype: "Data", label: __("Zone"), change: go },
				{ fieldtype: "Column Break" },
				{ fieldname: "prior_claims", fieldtype: "Int", label: __("Claims in the Last 3 Years"), change: go },
				{ fieldname: "claim_free_years", fieldtype: "Int", label: __("Claim-Free Years"), change: go },
				{ fieldname: "instalment_plan", fieldtype: "Link", options: "Insure Instalment Plan", label: __("Instalment Plan"), get_query: () => ({ filters: { is_active: 1 } }), change: go },
				{ fieldtype: "Section Break", label: __("Coverages") },
				{ fieldname: "coverages_html", fieldtype: "HTML" },
			],
		});
		this.form.make();
		this.form.fields_dict.coverages_html.$wrapper.on("change", "input", go);
	}

	load_product() {
		const product = this.form.get_value("product");
		if (!product) return;
		frappe.db.get_doc("Insure Product", product).then((p) => {
			this.product = p;
			this.form.fields_dict.coverages_html.$wrapper.html(
				p.coverages
					.map((c) => `<label class="mr-4"><input type="checkbox" value="${insure_core.e(c.coverage_code)}" checked ${c.is_mandatory ? "disabled" : ""}> ${insure_core.e(c.coverage_name)}</label>`)
					.join("")
			);
			this.calculate();
		});
	}

	calculate() {
		const v = this.form.get_values(true);
		if (!v.product || !flt(v.sum_insured)) return;
		const coverages = this.form.fields_dict.coverages_html.$wrapper.find("input:checked").map((_i, el) => el.value).get();
		insure_core.call("quick_quote", { ...v, coverages: JSON.stringify(coverages) }).then((r) => this.render(r, v, coverages));
	}

	render(r, v, coverages) {
		const m = insure_core.money;
		const row = (label, value, cls = "") => `<tr class="${cls}"><td>${label}</td><td>${value}</td></tr>`;
		this.$result.html(`
			<div class="ic-grid-2">
				<div class="ic-panel">
					<h5>${__("Premium")}</h5>
					<table class="ic-breakdown" style="width: 100%">
						${row(__("Base premium"), m(r.base_premium))}
						${row(__("Rating factors {0}", [insure_core.pct(r.factor_percent)]), m(r.factor_amount))}
						${row(__("No-claim discount {0}", [insure_core.pct(r.ncd_percent)]), "−" + m(r.ncd_amount))}
						${flt(r.instalment_loading) ? row(__("Instalment loading"), m(r.instalment_loading)) : ""}
						${row(__("Net premium"), m(r.net_premium), "total")}
						${row(__("Policy fee"), m(r.policy_fee))}
						${row(__("Premium tax"), m(r.premium_tax))}
						${row(__("Total to pay"), `<span style="font-size: 18px">${m(r.gross_premium)}</span>`, "total")}
					</table>
					${r.referrals.length ? `<div class="text-warning mt-3">${__("Needs an underwriter")}: ${r.referrals.map(insure_core.e).join("; ")}</div>` : ""}
					<button class="btn btn-primary btn-sm mt-3 ic-make-quote">${__("Create Quote")}</button>
				</div>
				<div class="ic-panel">
					<h5>${__("Coverages")}</h5>
					<table class="ic-table">
						<tr><th>${__("Coverage")}</th><th class="num">${__("Limit")}</th><th class="num">${__("Annual premium")}</th></tr>
						${r.coverages.map((c) => `<tr><td>${insure_core.e(c.coverage_name)}</td><td class="num">${m(c.limit)}</td><td class="num">${m(c.premium)}</td></tr>`).join("")}
					</table>
					<h5 class="mt-3">${__("How it was rated")}</h5>
					${r.notes.map((n) => `<div class="ic-muted small">${insure_core.e(n)}</div>`).join("")}
				</div>
			</div>`);
		this.$result.find(".ic-make-quote").on("click", () =>
			frappe.new_doc("Insure Quote", {
				product: v.product,
				sum_insured: v.sum_insured,
				start_date: v.start_date,
				rating_zone: v.zone,
				prior_claims: v.prior_claims,
				claim_free_years: v.claim_free_years,
				instalment_plan: v.instalment_plan,
			})
		);
	}
};
