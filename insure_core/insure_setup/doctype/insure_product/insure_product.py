# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import re

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, flt

from insure_core.utils import calculations as calc


class InsureProduct(Document):
	def validate(self):
		self.product_code = (self.product_code or "").strip().upper()
		if not re.fullmatch(r"[A-Z0-9-]{2,12}", self.product_code):
			frappe.throw(_("The product code is 2 to 12 letters, digits or dashes."))
		if not 1 <= cint(self.term_months) <= 36:
			frappe.throw(_("The term is between 1 and 36 months."))
		if flt(self.max_sum_insured) and flt(self.auto_accept_limit) > flt(self.max_sum_insured):
			frappe.throw(_("The auto-accept limit cannot be above the maximum sum insured."))
		self.validate_coverages()
		self.validate_factors()
		self.validate_cancellation()
		try:
			calc.parse_scale(self.ncd_scale)
		except ValueError:
			frappe.throw(
				_("Write the no-claim discount scale as percentages between 0 and 99, like 0,10,20,30.")
			)

	def validate_coverages(self):
		if not self.coverages:
			frappe.throw(_("Add at least one coverage."))
		seen = set()
		for row in self.coverages:
			row.coverage_code = (row.coverage_code or "").strip().upper()
			if row.coverage_code in seen:
				frappe.throw(_("Row {0}: coverage {1} is listed twice.").format(row.idx, row.coverage_code))
			seen.add(row.coverage_code)
			if flt(row.rate) < 0 or flt(row.deductible) < 0 or flt(row.limit_amount) < 0:
				frappe.throw(_("Row {0}: rates, limits and deductibles cannot be negative.").format(row.idx))
			if row.rate_type != "Flat" and flt(row.rate) > 100:
				frappe.throw(_("Row {0}: a rate above 100% of the limit is not a premium.").format(row.idx))
			for field in ("limit_percent", "deductible_percent", "co_insurance_percent"):
				if not 0 <= flt(row.get(field)) <= 100:
					frappe.throw(_("Row {0}: percentages are between 0 and 100.").format(row.idx))
			if not flt(row.limit_amount) and not flt(row.limit_percent):
				row.limit_percent = 100
		if not any(cint(row.is_mandatory) for row in self.coverages):
			self.coverages[0].is_mandatory = 1

	def validate_factors(self):
		for row in self.rating_factors:
			if row.variable == "Zone":
				if not (row.zone or "").strip():
					frappe.throw(_("Row {0}: name the zone.").format(row.idx))
			elif flt(row.to_value) and flt(row.from_value) > flt(row.to_value):
				frappe.throw(_("Row {0}: the band starts after it ends.").format(row.idx))
			if flt(row.loading_percent) <= -100:
				frappe.throw(_("Row {0}: a discount must be less than 100%.").format(row.idx))

	def validate_cancellation(self):
		if flt(self.cancellation_fee) < 0:
			frappe.throw(_("The cancellation fee cannot be negative."))
		if self.cancellation_method != "Short Rate":
			return
		if not self.short_rate_table:
			frappe.throw(_("Fill in the short-rate table or use pro-rata cancellation."))
		rows = sorted(self.short_rate_table, key=lambda r: cint(r.months_in_force))
		last_months, last_pct = 0, 0.0
		for row in rows:
			if cint(row.months_in_force) <= last_months:
				frappe.throw(_("Each short-rate row needs more months in force than the one before."))
			if not last_pct <= flt(row.retained_percent) <= 100:
				frappe.throw(_("The premium kept must grow with the months in force and stay at most 100%."))
			last_months, last_pct = cint(row.months_in_force), flt(row.retained_percent)
