# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, flt

from insure_core.utils.settings import clear_cache


class InsureCoreSettings(Document):
	def validate(self):
		for field in (
			"grace_days",
			"reinstatement_days",
			"invoice_days_before",
			"quote_validity_days",
			"renewal_notice_days",
			"claim_sla_days",
			"late_reporting_days",
			"reminder_days_before",
		):
			if cint(self.get(field)) < 0:
				frappe.throw(_("{0} cannot be negative.").format(_(self.meta.get_label(field))))
		if not 0 <= flt(self.premium_tax_percent) < 100:
			frappe.throw(_("The premium tax must be between 0 and 100%."))
		if not 0 <= cint(self.fraud_review_score) <= 100:
			frappe.throw(_("The fraud review score is between 0 and 100."))
		if flt(self.policy_fee) < 0 or flt(self.adjuster_approval_limit) < 0:
			frappe.throw(_("Amounts cannot be negative."))

	def on_update(self):
		clear_cache()
