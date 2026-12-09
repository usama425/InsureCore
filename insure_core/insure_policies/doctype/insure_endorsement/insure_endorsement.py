# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

from frappe.model.document import Document

from insure_core.utils import endorsements


class InsureEndorsement(Document):
	def validate(self):
		endorsements.validate(self)

	def on_submit(self):
		endorsements.on_submit(self)

	def before_cancel(self):
		endorsements.before_cancel(self)

	def on_cancel(self):
		endorsements.on_cancel(self)
