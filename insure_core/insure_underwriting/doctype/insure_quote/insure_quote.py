# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

from frappe.model.document import Document

from insure_core.utils import underwriting


class InsureQuote(Document):
	def validate(self):
		underwriting.validate_quote(self)

	def before_insert(self):
		self.status = "Draft"
		self.policy = None
