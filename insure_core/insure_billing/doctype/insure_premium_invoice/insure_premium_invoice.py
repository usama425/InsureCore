# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

from frappe.model.document import Document

from insure_core.utils import billing


class InsurePremiumInvoice(Document):
	def validate(self):
		billing.validate_invoice(self)

	def on_submit(self):
		billing.on_invoice_submit(self)

	def before_cancel(self):
		billing.before_invoice_cancel(self)

	def on_cancel(self):
		billing.on_invoice_cancel(self)
