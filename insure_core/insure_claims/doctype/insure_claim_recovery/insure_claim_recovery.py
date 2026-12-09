# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

from frappe.model.document import Document

from insure_core.utils import claims


class InsureClaimRecovery(Document):
	def validate(self):
		claims.validate_recovery(self)

	def on_submit(self):
		claims.on_recovery(self)

	def on_cancel(self):
		claims.on_recovery(self)
