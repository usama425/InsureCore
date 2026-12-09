# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document


class InsureCommission(Document):
	"""Made by premium receipts; only its status moves afterwards."""

	def validate(self):
		if not self.is_new() and not self.flags.ignore_permissions:
			for field in ("agent", "policy", "amount", "premium_basis", "commission_percent"):
				if self.has_value_changed(field):
					frappe.throw(_("Commission entries cannot be edited."))
