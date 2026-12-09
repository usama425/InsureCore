# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

from frappe.model.document import Document

from insure_core.utils import billing


class InsurePremiumReceipt(Document):
	def validate(self):
		billing.validate_receipt(self)

	def on_submit(self):
		billing.on_receipt_submit(self)

	def before_cancel(self):
		billing.before_receipt_cancel(self)

	def on_cancel(self):
		billing.on_receipt_cancel(self)
