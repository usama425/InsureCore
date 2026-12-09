# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

from frappe.model.document import Document

from insure_core.utils import policies


class InsurePolicy(Document):
	def validate(self):
		policies.validate_policy(self)

	def before_submit(self):
		policies.before_submit(self)

	def on_submit(self):
		policies.on_submit(self)

	def before_cancel(self):
		policies.before_cancel(self)

	def on_cancel(self):
		policies.on_cancel(self)
