"""Premium billing: instalment invoices, receipts, credit notes, refunds and agent commission.

Each instalment of an issued policy is invoiced a few days before it is due (the first one at issue).
An endorsement that changes the premium is invoiced on submit; one that lowers it gets a Refund
invoice (negative), which is first set against what the policyholder still owes on the policy (a
Credit Note receipt, no money moves) and the rest is paid out with "Mark Refunded".

A receipt pays invoices, oldest first unless allocated by hand. Every allocation earns the policy's
agent commission on the net premium inside it (not on fees and tax); refunds claw it back. Commission
is paid through a Commission Statement.
"""

import frappe
from frappe import _
from frappe.utils import add_days, flt, getdate, nowdate

from insure_core.utils import calculations as calc
from insure_core.utils import policies
from insure_core.utils.parties import commission_rate
from insure_core.utils.settings import setting_int

POSITIVE = ("Instalment", "Endorsement")


# ---------------------------------------------------------------- invoices
def make_invoice(
	policy, invoice_type, due_date, net, fee=0.0, tax=0.0, instalment_row=None, endorsement=None
) -> str:
	doc = frappe.get_doc(
		{
			"doctype": "Insure Premium Invoice",
			"policy": policy.name,
			"invoice_type": invoice_type,
			"posting_date": nowdate(),
			"due_date": due_date,
			"net_premium": calc.money(net),
			"policy_fee": calc.money(fee),
			"premium_tax": calc.money(tax),
			"instalment_row": instalment_row,
			"endorsement": endorsement,
			"is_first_premium": 1
			if instalment_row and policy.instalments and policy.instalments[0].name == instalment_row
			else 0,
		}
	)
	doc.flags.ignore_permissions = True
	doc.insert()
	doc.submit()
	return doc.name


def instalment_split(policy, row) -> tuple[float, float, float]:
	"""Net premium, fee and tax inside one instalment, in proportion to the gross premium."""
	share = flt(row.amount) / flt(policy.gross_premium) if flt(policy.gross_premium) else 0
	net = calc.money(flt(policy.net_premium) * share)
	fee = calc.money(flt(policy.policy_fee) * share)
	return net, fee, calc.money(flt(row.amount) - net - fee)


def invoice_due_instalments(policy, today=None, first_only=False) -> list[str]:
	"""Invoice the instalments due within the settings' lead time (and always the first one)."""
	doc = frappe.get_doc("Insure Policy", policy) if isinstance(policy, str) else policy
	if doc.docstatus != 1 or doc.status in ("Cancelled", "Expired", "Renewed"):
		return []
	horizon = add_days(today or nowdate(), setting_int("invoice_days_before", 15))
	made = []
	for i, row in enumerate(doc.instalments):
		if row.invoice or row.status == "Cancelled":
			continue
		if i > 0 and (first_only or getdate(row.due_date) > getdate(horizon)):
			continue
		net, fee, tax = instalment_split(doc, row)
		name = make_invoice(doc, "Instalment", row.due_date, net, fee, tax, instalment_row=row.name)
		row.invoice, row.status = name, "Unpaid"
		frappe.db.set_value(
			"Insure Instalment", row.name, {"invoice": name, "status": "Unpaid"}, update_modified=False
		)
		made.append(name)
	if made:
		policies.refresh(doc)
	return made


def invoice_all_due(today=None) -> int:
	horizon = add_days(today or nowdate(), setting_int("invoice_days_before", 15))
	parents = frappe.get_all(
		"Insure Instalment",
		filters={"parenttype": "Insure Policy", "status": "Not Invoiced", "due_date": ("<=", horizon)},
		pluck="parent",
		distinct=True,
	)
	return sum(len(invoice_due_instalments(p, today)) for p in parents)


def validate_invoice(doc) -> None:
	doc.grand_total = calc.money(flt(doc.net_premium) + flt(doc.policy_fee) + flt(doc.premium_tax))
	if doc.invoice_type == "Refund":
		if doc.grand_total >= 0:
			frappe.throw(_("A refund invoice has negative amounts."))
	elif doc.grand_total <= 0:
		frappe.throw(_("An invoice needs a positive amount."))
	if getdate(doc.due_date) < getdate(doc.posting_date) and doc.invoice_type != "Instalment":
		doc.due_date = doc.posting_date
	if doc.docstatus == 0:
		doc.paid_amount = 0
		doc.outstanding_amount = doc.grand_total
		doc.status = "Draft"


def on_invoice_submit(doc) -> None:
	set_invoice_status(doc)
	if doc.endorsement:
		frappe.db.set_value(
			"Insure Endorsement", doc.endorsement, "premium_invoice", doc.name, update_modified=False
		)
	if doc.invoice_type == "Refund":
		offset_refund(doc)
	refresh_policyholder(doc.policyholder)


def before_invoice_cancel(doc) -> None:
	if frappe.db.exists(
		"Insure Receipt Allocation",
		{"invoice": doc.name, "docstatus": 1, "parenttype": "Insure Premium Receipt"},
	):
		frappe.throw(_("Cancel the receipts that pay {0} first.").format(doc.name))
	if doc.refunded_on:
		frappe.throw(_("This refund was paid out."))


def on_invoice_cancel(doc) -> None:
	doc.db_set("status", "Cancelled")
	if doc.instalment_row:
		frappe.db.set_value(
			"Insure Instalment",
			doc.instalment_row,
			{"invoice": None, "status": "Not Invoiced", "paid_amount": 0},
		)
		policies.refresh(doc.policy)
	if doc.endorsement:
		frappe.db.set_value(
			"Insure Endorsement", doc.endorsement, "premium_invoice", None, update_modified=False
		)
	refresh_policyholder(doc.policyholder)


def set_invoice_status(doc, today=None) -> None:
	"""Paid amount from receipts (and a paid-out refund), outstanding and status; mirrored on the instalment."""
	paid = frappe.db.sql(
		"""select coalesce(sum(a.allocated_amount), 0) from `tabInsure Receipt Allocation` a
		join `tabInsure Premium Receipt` r on r.name = a.parent
		where a.invoice = %s and r.docstatus = 1""",
		doc.name,
	)[0][0]
	if doc.refunded_on:
		paid = flt(paid) + (flt(doc.grand_total) - flt(paid))
	paid = calc.money(paid)
	outstanding = calc.money(flt(doc.grand_total) - paid)
	status = calc.invoice_status(doc.grand_total, outstanding, doc.due_date, today or nowdate())
	doc.db_set(
		{"paid_amount": paid, "outstanding_amount": outstanding, "status": status}, update_modified=False
	)
	if doc.instalment_row:
		row_status = {"Paid": "Paid", "Partly Paid": "Partly Paid", "Overdue": "Overdue"}.get(
			status, "Unpaid"
		)
		frappe.db.set_value(
			"Insure Instalment",
			doc.instalment_row,
			{"paid_amount": paid, "status": row_status},
			update_modified=False,
		)
		policies.refresh(doc.policy, today)


def refresh_overdue(today=None) -> int:
	names = frappe.get_all(
		"Insure Premium Invoice",
		filters={
			"docstatus": 1,
			"status": ("in", ("Unpaid", "Partly Paid")),
			"due_date": ("<", today or nowdate()),
		},
		pluck="name",
	)
	for name in names:
		set_invoice_status(frappe.get_doc("Insure Premium Invoice", name), today)
	return len(names)


def offset_refund(refund) -> str | None:
	"""Set a refund against the policy's unpaid invoices with a Credit Note receipt."""
	owed = frappe.get_all(
		"Insure Premium Invoice",
		filters={"policy": refund.policy, "docstatus": 1, "outstanding_amount": (">", 0)},
		fields=["name", "due_date", "outstanding_amount as outstanding"],
	)
	allocations, _left = calc.allocate_oldest_first(-flt(refund.outstanding_amount), owed)
	if not allocations:
		return None
	total = sum(a["allocated_amount"] for a in allocations)
	receipt = frappe.get_doc(
		{
			"doctype": "Insure Premium Receipt",
			"policyholder": refund.policyholder,
			"posting_date": nowdate(),
			"mode_of_payment": "Credit Note",
			"reference_no": refund.name,
			"amount": 0,
			"allocations": [*allocations, {"invoice": refund.name, "allocated_amount": -total}],
			"remarks": _("Refund {0} set against unpaid premium").format(refund.name),
		}
	)
	receipt.flags.ignore_permissions = True
	receipt.insert()
	receipt.submit()
	return receipt.name


def mark_refunded(invoice, refunded_on, reference) -> None:
	if invoice.docstatus != 1 or flt(invoice.outstanding_amount) >= 0:
		frappe.throw(_("There is no refund left to pay on {0}.").format(invoice.name))
	from insure_core.utils import accounting

	invoice.db_set({"refunded_on": refunded_on or nowdate(), "refund_reference": reference})
	accounting.post_refund(invoice)
	set_invoice_status(invoice)
	refresh_policyholder(invoice.policyholder)


# ---------------------------------------------------------------- receipts
def validate_receipt(doc) -> None:
	credit_note = doc.mode_of_payment == "Credit Note"
	if not doc.allocations:
		if credit_note or not flt(doc.amount):
			frappe.throw(_("Allocate the receipt to invoices."))
		owed = frappe.get_all(
			"Insure Premium Invoice",
			filters={"policyholder": doc.policyholder, "docstatus": 1, "outstanding_amount": (">", 0)},
			fields=["name", "due_date", "outstanding_amount as outstanding"],
		)
		allocations, left = calc.allocate_oldest_first(doc.amount, owed)
		if left > calc.EPS:
			frappe.throw(
				_("Only {0} is owed by {1}.").format(
					frappe.format(flt(doc.amount) - left, "Currency"), doc.holder_name or doc.policyholder
				)
			)
		doc.set("allocations", allocations)
	seen = set()
	for row in doc.allocations:
		inv = frappe.db.get_value(
			"Insure Premium Invoice",
			row.invoice,
			["policyholder", "policy", "due_date", "outstanding_amount", "docstatus", "grand_total"],
			as_dict=True,
		)
		if not inv or inv.docstatus != 1:
			frappe.throw(_("Row {0}: invoice {1} is not submitted.").format(row.idx, row.invoice))
		if inv.policyholder != doc.policyholder:
			frappe.throw(
				_("Row {0}: invoice {1} belongs to another policyholder.").format(row.idx, row.invoice)
			)
		if row.invoice in seen:
			frappe.throw(_("Row {0}: invoice {1} is listed twice.").format(row.idx, row.invoice))
		seen.add(row.invoice)
		row.policy, row.due_date, row.outstanding = inv.policy, inv.due_date, inv.outstanding_amount
		amount, outstanding = flt(row.allocated_amount), flt(inv.outstanding_amount)
		if flt(inv.grand_total) < 0:
			if not credit_note or not outstanding - calc.EPS <= amount < 0:
				frappe.throw(
					_(
						"Row {0}: a refund can only be set off by a credit note, up to what is left of it."
					).format(row.idx)
				)
		elif not 0 < amount <= outstanding + calc.EPS:
			frappe.throw(
				_("Row {0}: allocate between 0 and the {1} outstanding.").format(row.idx, outstanding)
			)
	doc.allocated_amount = calc.money(sum(flt(r.allocated_amount) for r in doc.allocations))
	if credit_note:
		if abs(doc.allocated_amount) > calc.EPS:
			frappe.throw(_("A credit note's allocations must add up to zero."))
		doc.amount = 0
	elif not flt(doc.amount):
		doc.amount = doc.allocated_amount
	elif abs(flt(doc.amount) - doc.allocated_amount) > calc.EPS:
		frappe.throw(_("Allocate the whole {0}.").format(frappe.format(doc.amount, "Currency")))


def on_receipt_submit(doc) -> None:
	agents = set()
	for row in doc.allocations:
		set_invoice_status(frappe.get_doc("Insure Premium Invoice", row.invoice))
		if earn_commission(doc, row):
			agents.add(frappe.db.get_value("Insure Premium Invoice", row.invoice, "agent"))
	refresh_policyholder(doc.policyholder)
	for agent in agents:
		refresh_agent(agent)


def before_receipt_cancel(doc) -> None:
	locked = frappe.db.get_value(
		"Insure Commission", {"receipt": doc.name, "status": ("in", ("In Statement", "Paid"))}, "statement"
	)
	if locked:
		frappe.throw(
			_("Commission on this receipt is in statement {0}: cancel the statement first.").format(locked)
		)


def on_receipt_cancel(doc) -> None:
	for name in frappe.get_all("Insure Commission", filters={"receipt": doc.name}, pluck="name"):
		frappe.db.set_value("Insure Commission", name, "status", "Cancelled")
	for row in doc.allocations:
		set_invoice_status(frappe.get_doc("Insure Premium Invoice", row.invoice))
	refresh_policyholder(doc.policyholder)


# ---------------------------------------------------------------- commission
def earn_commission(receipt, row) -> str | None:
	inv = frappe.db.get_value(
		"Insure Premium Invoice", row.invoice, ["agent", "policy", "net_premium", "grand_total"], as_dict=True
	)
	if not inv.agent:
		return None
	product, is_renewal = frappe.db.get_value("Insure Policy", inv.policy, ["product", "is_renewal"])
	rate = commission_rate(inv.agent, product, bool(is_renewal))
	basis = calc.premium_basis(row.allocated_amount, inv.net_premium, inv.grand_total)
	amount = calc.money(calc.pct_of(basis, rate))
	if not amount:
		return None
	doc = frappe.get_doc(
		{
			"doctype": "Insure Commission",
			"agent": inv.agent,
			"policy": inv.policy,
			"invoice": row.invoice,
			"receipt": receipt.name,
			"posting_date": receipt.posting_date,
			"premium_basis": basis,
			"commission_percent": rate,
			"amount": amount,
			"is_clawback": 1 if amount < 0 else 0,
			"status": "Earned",
		}
	)
	doc.insert(ignore_permissions=True)
	return doc.name


def fill_statement(doc) -> None:
	rows = frappe.get_all(
		"Insure Commission",
		filters={
			"agent": doc.agent,
			"status": "Earned",
			"posting_date": ("between", (doc.from_date, doc.to_date)),
		},
		fields=["name", "policy", "posting_date", "premium_basis", "amount"],
		order_by="posting_date asc",
	)
	doc.set(
		"lines",
		[
			{
				"commission": r.name,
				"policy": r.policy,
				"posting_date": r.posting_date,
				"premium_basis": r.premium_basis,
				"amount": r.amount,
			}
			for r in rows
		],
	)


def validate_statement(doc) -> None:
	if getdate(doc.from_date) > getdate(doc.to_date):
		frappe.throw(_("The period ends before it starts."))
	if doc.docstatus == 0:
		if not doc.lines:
			fill_statement(doc)
		doc.status = "Draft"
	for row in doc.lines:
		agent, status, statement = frappe.db.get_value(
			"Insure Commission", row.commission, ["agent", "status", "statement"]
		)
		if agent != doc.agent or (status != "Earned" and statement != doc.name):
			frappe.throw(
				_("Row {0}: commission {1} is not open for this agent.").format(row.idx, row.commission)
			)
	doc.total_commission = calc.money(sum(flt(r.amount) for r in doc.lines if flt(r.amount) > 0))
	doc.total_clawback = calc.money(sum(flt(r.amount) for r in doc.lines if flt(r.amount) < 0))
	doc.payable_amount = calc.money(doc.total_commission + doc.total_clawback)


def on_statement_submit(doc) -> None:
	if not doc.lines:
		frappe.throw(_("There is no commission in this period."))
	for row in doc.lines:
		frappe.db.set_value(
			"Insure Commission", row.commission, {"status": "In Statement", "statement": doc.name}
		)
	doc.db_set("status", "Unpaid")
	refresh_agent(doc.agent)


def on_statement_cancel(doc) -> None:
	if doc.paid_on:
		frappe.throw(_("This statement was paid."))
	for row in doc.lines:
		frappe.db.set_value("Insure Commission", row.commission, {"status": "Earned", "statement": None})
	doc.db_set("status", "Cancelled")
	refresh_agent(doc.agent)


def mark_statement_paid(doc, paid_on, reference) -> None:
	if doc.docstatus != 1 or doc.status != "Unpaid":
		frappe.throw(_("Only an unpaid statement can be marked paid."))
	doc.db_set({"status": "Paid", "paid_on": paid_on or nowdate(), "payment_reference": reference})
	for row in doc.lines:
		frappe.db.set_value("Insure Commission", row.commission, "status", "Paid")
	refresh_agent(doc.agent)


# ---------------------------------------------------------------- summaries
def refresh_policyholder(policyholder: str) -> None:
	if not policyholder:
		return
	active = frappe.db.count(
		"Insure Policy", {"policyholder": policyholder, "docstatus": 1, "status": ("in", policies.IN_FORCE)}
	)
	billed, outstanding = frappe.db.sql(
		"""select coalesce(sum(grand_total), 0), coalesce(sum(case when outstanding_amount > 0 then outstanding_amount else 0 end), 0)
		from `tabInsure Premium Invoice` where policyholder = %s and docstatus = 1""",
		policyholder,
	)[0]
	frappe.db.set_value(
		"Insure Policyholder",
		policyholder,
		{"active_policies": active, "total_premium": flt(billed), "outstanding_amount": flt(outstanding)},
		update_modified=False,
	)


def refresh_agent(agent: str) -> None:
	if not agent:
		return
	year_start = getdate(nowdate()).replace(month=1, day=1)
	written = frappe.db.sql(
		"""select coalesce(sum(net_premium), 0) from `tabInsure Premium Invoice`
		where agent = %s and docstatus = 1 and posting_date >= %s""",
		(agent, year_start),
	)[0][0]
	sums = dict(
		frappe.db.sql(
			"""select status, coalesce(sum(amount), 0) from `tabInsure Commission`
			where agent = %s and posting_date >= %s and status != 'Cancelled' group by status""",
			(agent, year_start),
		)
	)
	frappe.db.set_value(
		"Insure Agent",
		agent,
		{
			"premium_written": flt(written),
			"commission_earned": calc.money(sum(flt(v) for v in sums.values())),
			"commission_paid": flt(sums.get("Paid")),
			"commission_due": calc.money(flt(sums.get("Earned")) + flt(sums.get("In Statement"))),
		},
		update_modified=False,
	)
