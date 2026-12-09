# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import re

import frappe
from frappe import _
from frappe.model.document import Document


class InsureLine(Document):
	def validate(self):
		self.line_code = (self.line_code or "").strip().upper()
		if not re.fullmatch(r"[A-Z]{2,4}", self.line_code):
			frappe.throw(_("The line code is 2 to 4 letters, like MOT or PROP."))
