# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt

from insure_core.utils import claims


class InsureClaim(Document):
	def before_insert(self):
		self.status = "Reported"
		for field in ("reserve_amount", "paid_amount", "recovered_amount", "incurred_amount"):
			self.set(field, 0)

	def validate(self):
		claims.validate_claim(self)

	def after_insert(self):
		claims.after_insert(self)

	def on_trash(self):
		if flt(self.paid_amount) or frappe.db.exists(
			"Insure Claim Payment", {"claim": self.name, "docstatus": ("<", 2)}
		):
			frappe.throw(_("A claim with payments cannot be deleted."))
		frappe.db.delete("Insure Claim Reserve", {"claim": self.name})
