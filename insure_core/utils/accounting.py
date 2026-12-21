"""Optional ERPNext accounting.

With ERPNext installed and "Post to ERPNext" ticked in InsureCore Settings, InsureCore writes a draft
Journal Entry for the accountant to review for each of these:

- Premium Invoice: Dr receivable (the policyholder's Customer), Cr premium income, fee income, tax.
  A refund invoice is the same entry reversed.
- Premium Receipt: Dr bank, Cr receivable. A credit note moves no money and posts nothing.
- Refund paid out: Dr receivable, Cr bank.
- Claim Payment: Dr claims expense, Cr bank. Claim Recovery: Dr bank, Cr recoveries.
- Commission Statement: Dr commission expense, Cr commission payable (the agent's Supplier).

Without ERPNext none of this runs: the fields do not exist and the hooks return at once. A draft
entry is deleted with the document that made it; a submitted one must be cancelled in accounts first.
"""

import frappe
from frappe import _
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.utils import cint, flt, get_link_to_form, nowdate

from insure_core.utils.roles import BILLING, MANAGER
from insure_core.utils.settings import erpnext_installed, get_settings, settings_link

POSTED = (
	"Insure Premium Invoice",
	"Insure Premium Receipt",
	"Insure Claim Payment",
	"Insure Claim Recovery",
	"Insure Commission Statement",
)


# ---------------------------------------------------------------- fields
def get_custom_fields() -> dict:
	def link(fieldname, label, options, after, description=None, **extra):
		field = {
			"fieldname": fieldname,
			"fieldtype": "Link",
			"label": label,
			"options": options,
			"insert_after": after,
		}
		if description:
			field["description"] = description
		field.update(extra)
		return field

	def je(after):
		return link(
			"journal_entry",
			"Journal Entry",
			"Journal Entry",
			after,
			read_only=1,
			no_copy=1,
			allow_on_submit=1,
		)

	return {
		"InsureCore Settings": [
			{
				"fieldname": "accounting_tab",
				"fieldtype": "Tab Break",
				"label": "Accounting",
				"insert_after": "send_daily_digest",
			},
			{
				"fieldname": "accounting_section",
				"fieldtype": "Section Break",
				"label": "ERPNext",
				"insert_after": "accounting_tab",
				"description": "Invoices, receipts, claim payments, recoveries and commission statements become draft Journal Entries for your accountant to review.",
			},
			{
				"fieldname": "post_to_erpnext",
				"fieldtype": "Check",
				"label": "Post to ERPNext",
				"insert_after": "accounting_section",
			},
			link("company", "Company", "Company", "post_to_erpnext"),
			link("cost_center", "Cost Center", "Cost Center", "company"),
			link(
				"bank_account",
				"Bank Account",
				"Account",
				"cost_center",
				"Money in and out: receipts, refunds and claim payments.",
			),
			{"fieldname": "accounting_column", "fieldtype": "Column Break", "insert_after": "bank_account"},
			link("receivable_account", "Premium Receivable Account", "Account", "accounting_column"),
			link("premium_income_account", "Premium Income Account", "Account", "receivable_account"),
			link("fee_income_account", "Policy Fee Income Account", "Account", "premium_income_account"),
			link("premium_tax_account", "Premium Tax Account", "Account", "fee_income_account"),
			{
				"fieldname": "accounting_column_2",
				"fieldtype": "Column Break",
				"insert_after": "premium_tax_account",
			},
			link("claims_expense_account", "Claims Expense Account", "Account", "accounting_column_2"),
			link("recoveries_account", "Claim Recoveries Account", "Account", "claims_expense_account"),
			link("commission_expense_account", "Commission Expense Account", "Account", "recoveries_account"),
			link(
				"commission_payable_account",
				"Commission Payable Account",
				"Account",
				"commission_expense_account",
			),
		],
		"Insure Policyholder": [link("customer", "Customer", "Customer", "user", read_only=1, no_copy=1)],
		"Insure Agent": [link("supplier", "Supplier", "Supplier", "user", read_only=1, no_copy=1)],
		"Insure Premium Invoice": [
			je("outstanding_amount"),
			link(
				"refund_journal_entry",
				"Refund Journal Entry",
				"Journal Entry",
				"refund_reference",
				read_only=1,
				no_copy=1,
				allow_on_submit=1,
			),
		],
		"Insure Premium Receipt": [je("allocated_amount")],
		"Insure Claim Payment": [je("reference_no")],
		"Insure Claim Recovery": [je("reference_no")],
		"Insure Commission Statement": [je("payment_reference")],
	}


def sync_custom_fields():
	if not erpnext_installed():
		return
	create_custom_fields(get_custom_fields(), update=True)
	from frappe.permissions import add_permission

	# the staff who post need to read what the entries point at
	for doctype in ("Account", "Cost Center", "Company", "Customer", "Supplier"):
		for role in (MANAGER, BILLING):
			if not frappe.db.exists("Custom DocPerm", {"parent": doctype, "role": role}):
				add_permission(doctype, role, 0)


# ---------------------------------------------------------------- posting
def posting_enabled() -> bool:
	return (
		erpnext_installed()
		and frappe.get_meta("Insure Premium Invoice").has_field("journal_entry")
		and bool(cint(get_settings().get("post_to_erpnext")))
	)


def _require(fieldname: str):
	value = get_settings().get(fieldname)
	if not value:
		label = frappe.get_meta("InsureCore Settings").get_label(fieldname)
		frappe.throw(
			_("Set {0} in {1} ({2} tab).").format(frappe.bold(_(label)), settings_link(), _("Accounting")),
			title=_("Setup Required"),
		)
	return value


def _default(doctype: str, settings_doctype: str, field: str, root: str) -> str:
	value = frappe.db.get_single_value(settings_doctype, field)
	return value or frappe.db.get_value(doctype, {"is_group": 0}, "name") or root


def ensure_customer(policyholder: str) -> str:
	holder = frappe.get_doc("Insure Policyholder", policyholder)
	if holder.get("customer") and frappe.db.exists("Customer", holder.customer):
		return holder.customer
	customer = frappe.get_doc(
		{
			"doctype": "Customer",
			"customer_name": holder.holder_name,
			"customer_type": "Company" if holder.holder_type == "Company" else "Individual",
			"customer_group": _default(
				"Customer Group", "Selling Settings", "customer_group", "All Customer Groups"
			),
			"territory": _default("Territory", "Selling Settings", "territory", "All Territories"),
			"email_id": holder.email,
			"mobile_no": holder.mobile,
		}
	)
	customer.flags.ignore_permissions = True
	customer.insert()
	holder.db_set("customer", customer.name, update_modified=False)
	return customer.name


def ensure_supplier(agent: str) -> str:
	doc = frappe.get_doc("Insure Agent", agent)
	if doc.get("supplier") and frappe.db.exists("Supplier", doc.supplier):
		return doc.supplier
	supplier = frappe.get_doc(
		{
			"doctype": "Supplier",
			"supplier_name": doc.agent_name,
			"supplier_group": _default(
				"Supplier Group", "Buying Settings", "supplier_group", "All Supplier Groups"
			),
		}
	)
	supplier.flags.ignore_permissions = True
	supplier.insert()
	doc.db_set("supplier", supplier.name, update_modified=False)
	return supplier.name


def _journal_entry(
	doc, remark: str, rows: list[tuple], field: str = "journal_entry", posting_date=None
) -> str | None:
	"""rows: (account, debit, credit, party_type, party). Amounts are made positive by side."""
	rows = [r for r in rows if abs(flt(r[1])) >= 0.005 or abs(flt(r[2])) >= 0.005]
	if not rows:
		return None
	company = _require("company")
	cost_center = get_settings().get("cost_center") or frappe.get_cached_value(
		"Company", company, "cost_center"
	)
	je = frappe.new_doc("Journal Entry")
	je.update(
		{
			"voucher_type": "Journal Entry",
			"company": company,
			"posting_date": posting_date or doc.get("posting_date") or nowdate(),
			"user_remark": remark,
		}
	)
	for account, raw_debit, raw_credit, party_type, party in rows:
		debit, credit = flt(raw_debit), flt(raw_credit)
		if debit < 0 or credit < 0:  # a negative debit is a credit
			debit, credit = max(debit, 0) + max(-credit, 0), max(credit, 0) + max(-debit, 0)
		line = {
			"account": account,
			"debit_in_account_currency": debit,
			"credit_in_account_currency": credit,
			"cost_center": cost_center,
		}
		if party:
			line.update({"party_type": party_type, "party": party})
		je.append("accounts", line)
	je.flags.ignore_permissions = True
	je.insert()
	doc.db_set(field, je.name, update_modified=False)
	return je.name


def on_submit(doc, method=None):
	if not posting_enabled():
		return
	builder = {
		"Insure Premium Invoice": _invoice_rows,
		"Insure Premium Receipt": _receipt_rows,
		"Insure Claim Payment": _claim_payment_rows,
		"Insure Claim Recovery": _recovery_rows,
		"Insure Commission Statement": _statement_rows,
	}[doc.doctype]
	result = builder(doc)
	if result:
		_journal_entry(doc, *result)


def _invoice_rows(doc):
	customer = ensure_customer(doc.policyholder)
	rows = [
		(_require("receivable_account"), doc.grand_total, 0, "Customer", customer),
		(_require("premium_income_account"), 0, doc.net_premium, None, None),
	]
	if flt(doc.policy_fee):
		rows.append((_require("fee_income_account"), 0, doc.policy_fee, None, None))
	if flt(doc.premium_tax):
		rows.append((_require("premium_tax_account"), 0, doc.premium_tax, None, None))
	return _("Premium {0} on policy {1}").format(doc.name, doc.policy), rows


def _receipt_rows(doc):
	if doc.mode_of_payment == "Credit Note" or not flt(doc.amount):
		return None
	customer = ensure_customer(doc.policyholder)
	return (
		_("Premium receipt {0} from {1}").format(doc.name, doc.holder_name),
		[
			(_require("bank_account"), doc.amount, 0, None, None),
			(_require("receivable_account"), 0, doc.amount, "Customer", customer),
		],
	)


def _claim_payment_rows(doc):
	return (
		_("Claim {0} paid to {1} ({2})").format(doc.claim, doc.payee_name, doc.name),
		[
			(_require("claims_expense_account"), doc.amount, 0, None, None),
			(_require("bank_account"), 0, doc.amount, None, None),
		],
	)


def _recovery_rows(doc):
	return (
		_("{0} recovery on claim {1} from {2}").format(_(doc.recovery_type), doc.claim, doc.from_party),
		[
			(_require("bank_account"), doc.amount, 0, None, None),
			(_require("recoveries_account"), 0, doc.amount, None, None),
		],
	)


def _statement_rows(doc):
	supplier = ensure_supplier(doc.agent)
	return (
		_("Commission statement {0} for {1}").format(doc.name, doc.agent_name),
		[
			(_require("commission_expense_account"), doc.payable_amount, 0, None, None),
			(_require("commission_payable_account"), 0, doc.payable_amount, "Supplier", supplier),
		],
	)


def post_refund(invoice) -> str | None:
	"""A refund paid out: Dr receivable, Cr bank."""
	if not posting_enabled():
		return None
	customer = ensure_customer(invoice.policyholder)
	amount = -flt(invoice.grand_total)
	return _journal_entry(
		invoice,
		_("Refund {0} paid ({1})").format(invoice.name, invoice.refund_reference or ""),
		[
			(_require("receivable_account"), amount, 0, "Customer", customer),
			(_require("bank_account"), 0, amount, None, None),
		],
		field="refund_journal_entry",
		posting_date=invoice.refunded_on,
	)


# ---------------------------------------------------------------- cancelling
def _drop(doc, field: str) -> None:
	name = doc.get(field)
	if not name or not frappe.db.exists("Journal Entry", name):
		return
	if frappe.db.get_value("Journal Entry", name, "docstatus") == 1:
		frappe.throw(
			_("Cancel Journal Entry {0} in accounts first.").format(get_link_to_form("Journal Entry", name)),
			title=_("Booked in Accounts"),
		)
	doc.db_set(field, None, update_modified=False)
	frappe.delete_doc("Journal Entry", name, ignore_permissions=True)


def before_cancel(doc, method=None):
	"""A draft entry goes with the document; a submitted one must be cancelled by the accountant first."""
	if not erpnext_installed() or not frappe.get_meta(doc.doctype).has_field("journal_entry"):
		return
	_drop(doc, "journal_entry")
	if doc.doctype == "Insure Premium Invoice":
		_drop(doc, "refund_journal_entry")


def on_journal_entry_cancel(doc, method=None):
	"""An entry cancelled in accounts frees the InsureCore document that made it."""
	doc.ignore_linked_doctypes = (*tuple(doc.get("ignore_linked_doctypes") or ()), *POSTED)
	_unlink(doc)


def on_journal_entry_trash(doc, method=None):
	_unlink(doc)


def _unlink(doc):
	for doctype in POSTED:
		fields = ["journal_entry"] + (["refund_journal_entry"] if doctype == "Insure Premium Invoice" else [])
		for field in fields:
			if not frappe.get_meta(doctype).has_field(field):
				continue
			for name in frappe.get_all(doctype, filters={field: doc.name}, pluck="name"):
				frappe.db.set_value(doctype, name, field, None, update_modified=False)
