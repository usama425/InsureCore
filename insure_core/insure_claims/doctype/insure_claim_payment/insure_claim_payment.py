# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

from frappe.model.document import Document

from insure_core.utils import claims


class InsureClaimPayment(Document):
	def validate(self):
		if self.docstatus == 0:
			claims.validate_payment(self)

	def on_submit(self):
		claims.on_payment(self)

	def on_cancel(self):
		claims.on_payment(self, cancel=True)
