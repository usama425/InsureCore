# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

from frappe.model.document import Document

from insure_core.utils import billing


class InsureCommissionStatement(Document):
	def validate(self):
		billing.validate_statement(self)

	def on_submit(self):
		billing.on_statement_submit(self)

	def on_cancel(self):
		billing.on_statement_cancel(self)
