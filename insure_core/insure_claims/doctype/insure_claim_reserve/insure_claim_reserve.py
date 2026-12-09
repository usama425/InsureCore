# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document


class InsureClaimReserve(Document):
	"""A move of a claim's reserve. Rows are written by the claim and never changed."""

	def validate(self):
		if not self.is_new():
			frappe.throw(_("Reserve history cannot be edited: set a new reserve on the claim."))
