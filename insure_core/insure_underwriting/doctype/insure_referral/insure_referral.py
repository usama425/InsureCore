# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document


class InsureReferral(Document):
	def validate(self):
		if self.is_new():
			self.status = "Open"
			if frappe.db.exists("Insure Referral", {"quote": self.quote, "status": "Open"}):
				frappe.throw(_("Quote {0} is already waiting for an underwriter.").format(self.quote))
		elif self.has_value_changed("status") and not self.flags.ignore_permissions:
			frappe.throw(_("Use the Approve and Decline buttons."))
