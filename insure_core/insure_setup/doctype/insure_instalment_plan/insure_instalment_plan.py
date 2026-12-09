# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, flt

from insure_core.utils.calculations import FREQUENCY_MONTHS


class InsureInstalmentPlan(Document):
	def validate(self):
		if not 1 <= cint(self.instalments) <= 12:
			frappe.throw(_("A plan has 1 to 12 instalments."))
		if (cint(self.instalments) - 1) * FREQUENCY_MONTHS[self.frequency] >= 12:
			frappe.throw(_("The last instalment must fall inside a 12-month policy."))
		if not 0 <= flt(self.loading_percent) < 50:
			frappe.throw(_("The instalment loading is between 0 and 50%."))
		if not 0 <= flt(self.deposit_percent) < 100:
			frappe.throw(_("The first instalment is less than 100% of the premium."))
