frappe.pages["insure-claims-board"].on_page_load = (wrapper) => {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Claims Board"), single_column: true });
	const board = new insure_core.ClaimsBoard(page);
	page.set_primary_action(__("New Claim"), () => frappe.new_doc("Insure Claim"), "add");
	page.add_field({
		fieldname: "only_mine",
		fieldtype: "Check",
		label: __("Only my claims"),
		default: frappe.user.has_role("Insure Manager") ? 0 : 1,
		change() {
			board.only_mine = this.get_value();
			board.load();
		},
	});
	board.only_mine = frappe.user.has_role("Insure Manager") ? 0 : 1;
	frappe.realtime.on("insure_claim_update", frappe.utils.debounce(() => board.load(), 1500));
	frappe.realtime.on("insure_update", (data) => data && data.kind === "claim" && board.load());
	wrapper.board = board;
};

frappe.pages["insure-claims-board"].on_page_show = (wrapper) => wrapper.board && wrapper.board.load();

insure_core.ClaimsBoard = class ClaimsBoard {
	static COLUMNS = ["Reported", "Under Assessment", "Pending Approval", "Approved", "Partly Paid"];

	constructor(page) {
		this.page = page;
		this.$root = $('<div class="ic-board"></div>').appendTo(page.main);
		this.$root.on("click", ".ic-card", (e) => frappe.set_route("Form", "Insure Claim", $(e.currentTarget).attr("data-name")));
	}

	load() {
		insure_core.call("claims_board", { only_mine: this.only_mine ? 1 : 0 }).then((rows) => this.render(rows));
	}

	render(rows) {
		const today = frappe.datetime.get_today();
		const m = insure_core.money;
		const card = (r) => {
			const late = r.decision_due && r.decision_due < today && ["Reported", "Under Assessment", "Pending Approval"].includes(r.status);
			const amount = flt(r.approved_amount) ? `${m(r.approved_amount)} <span class="ic-muted">${__("approved")}</span>` : `${m(r.claimed_amount)} <span class="ic-muted">${__("claimed")}</span>`;
			const paid = flt(r.paid_amount) ? `<div class="ic-muted">${__("Paid")} ${m(r.paid_amount)}</div>` : "";
			const flag = r.needs_review && !r.reviewed ? `<div class="ic-flag">${__("Fraud score {0}", [r.fraud_score])}</div>` : "";
			return `<div class="ic-card ${late ? "late" : ""}" data-name="${insure_core.e(r.name)}">
				<div class="ic-card-title">${insure_core.e(r.holder_name)}</div>
				<div class="ic-muted">${insure_core.e(r.name)} · ${insure_core.e(r.coverage_name || "")}</div>
				<div>${amount}</div>${paid}${flag}
				<div class="ic-muted">${__("Loss")} ${frappe.datetime.str_to_user(r.loss_date)}${late ? ` · <span class="text-danger">${__("decision overdue")}</span>` : ""}</div>
				${r.adjuster ? `<div class="ic-muted">${insure_core.e(frappe.user.full_name(r.adjuster))}</div>` : ""}
			</div>`;
		};
		this.$root.html(
			ClaimsBoard.COLUMNS.map((status) => {
				const items = rows.filter((r) => r.status === status);
				const total = items.reduce((s, r) => s + flt(r.reserve_amount), 0);
				return `<div class="ic-column">
					<h6><span>${insure_core.pill(status)} ${items.length}</span><span class="ic-muted small">${m(total)}</span></h6>
					${items.map(card).join("") || `<div class="ic-empty">${__("None")}</div>`}
				</div>`;
			}).join("")
		);
	}
};
const ClaimsBoard = insure_core.ClaimsBoard;
