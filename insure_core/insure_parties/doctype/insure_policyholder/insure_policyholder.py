# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import getdate, nowdate, validate_email_address

from insure_core.utils.calculations import age_on


class InsurePolicyholder(Document):
	def validate(self):
		self.holder_name = " ".join((self.holder_name or "").split())
		if self.email:
			self.email = self.email.strip().lower()
			validate_email_address(self.email, throw=True)
		if self.holder_type == "Company":
			self.date_of_birth = None
		elif self.date_of_birth:
			if getdate(self.date_of_birth) > getdate(nowdate()):
				frappe.throw(_("The date of birth is in the future."))
			if age_on(self.date_of_birth, nowdate()) > 120:
				frappe.throw(_("Check the date of birth."))
		if self.id_number:
			self.id_number = self.id_number.strip().upper()
			duplicate = frappe.db.get_value(
				"Insure Policyholder",
				{"id_type": self.id_type, "id_number": self.id_number, "name": ("!=", self.name)},
				"name",
			)
			if duplicate:
				frappe.throw(
					_("{0} {1} already belongs to {2}.").format(
						_(self.id_type or ""), self.id_number, duplicate
					)
				)
		if self.kyc_status == "Verified" and not self.id_number:
			frappe.throw(_("Record the ID number before marking the identity check verified."))
		if self.blocked and not (self.blocked_reason or "").strip():
			frappe.throw(_("Say why this policyholder must not be insured."))
