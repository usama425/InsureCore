# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt

from insure_core.utils.parties import give_agent_role
from insure_core.utils.settings import request_cache


class InsureAgent(Document):
	def validate(self):
		if self.email:
			self.email = self.email.strip().lower()
		if self.user:
			other = frappe.db.get_value(
				"Insure Agent", {"user": self.user, "name": ("!=", self.name)}, "name"
			)
			if other:
				frappe.throw(_("{0} is already the user of agent {1}.").format(self.user, other))
		if not 0 <= flt(self.commission_percent) <= 50:
			frappe.throw(_("Commission is between 0 and 50%."))
		seen = set()
		for row in self.rates:
			if row.product in seen:
				frappe.throw(_("Row {0}: {1} has two rates.").format(row.idx, row.product))
			seen.add(row.product)
			if not (0 <= flt(row.commission_percent) <= 50 and 0 <= flt(row.renewal_percent) <= 50):
				frappe.throw(_("Row {0}: commission is between 0 and 50%.").format(row.idx))

	def on_update(self):
		request_cache("agent_for_user").clear()
		if self.user and self.is_active:
			give_agent_role(self.user)
