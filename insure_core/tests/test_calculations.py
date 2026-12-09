"""Pure-logic tests: no database needed."""

from datetime import date
from typing import ClassVar

try:
	from frappe.tests import UnitTestCase
except ImportError:  # Frappe 15 and 14
	from frappe.tests.utils import FrappeTestCase as UnitTestCase

from insure_core.utils import calculations as calc

COVERAGES = [
	{"coverage_code": "OD", "rate_type": "Percent of Sum Insured", "rate": 2.5, "limit_percent": 100},
	{"coverage_code": "TPL", "rate_type": "Flat", "rate": 150, "limit_amount": 50000},
	{
		"coverage_code": "PA",
		"rate_type": "Percent of Sum Insured",
		"rate": 1,
		"limit_percent": 10,
		"selected": 0,
	},
]
FACTORS = [
	{"variable": "Insured Age", "from_value": 18, "to_value": 24, "loading_percent": 25},
	{"variable": "Insured Age", "from_value": 25, "to_value": 65, "loading_percent": 0},
	{"variable": "Insured Age", "from_value": 66, "to_value": 0, "loading_percent": 15, "refer": 1},
	{"variable": "Zone", "zone": "Metro", "loading_percent": 10},
	{"variable": "Prior Claims", "from_value": 2, "to_value": 0, "loading_percent": 20, "refer": 1},
]


class TestDates(UnitTestCase):
	def test_add_months_clamps_to_month_end(self):
		self.assertEqual(calc.add_months(date(2026, 1, 31), 1), date(2026, 2, 28))
		self.assertEqual(calc.add_months(date(2028, 1, 31), 1), date(2028, 2, 29))
		self.assertEqual(calc.add_months("2026-11-15", 3), date(2027, 2, 15))

	def test_term_end_and_days(self):
		self.assertEqual(calc.term_end(date(2026, 3, 1), 12), date(2027, 2, 28))
		self.assertEqual(calc.days_inclusive(date(2026, 1, 1), date(2026, 12, 31)), 365)

	def test_age_and_months_in_force(self):
		self.assertEqual(calc.age_on(date(1990, 6, 15), date(2026, 6, 14)), 35)
		self.assertEqual(calc.age_on(date(1990, 6, 15), date(2026, 6, 15)), 36)
		self.assertIsNone(calc.age_on(None, date(2026, 1, 1)))
		self.assertEqual(calc.months_in_force(date(2026, 1, 10), date(2026, 1, 10)), 0)
		self.assertEqual(calc.months_in_force(date(2026, 1, 10), date(2026, 1, 11)), 1)
		self.assertEqual(calc.months_in_force(date(2026, 1, 10), date(2026, 3, 10)), 2)
		self.assertEqual(calc.months_in_force(date(2026, 1, 10), date(2026, 3, 11)), 3)

	def test_money_rounds_half_up(self):
		self.assertEqual(calc.money(2.675), 2.68)
		self.assertEqual(calc.money(None), 0.0)


class TestNoClaimDiscount(UnitTestCase):
	def test_scale(self):
		self.assertEqual(calc.parse_scale("0, 10,20"), [0.0, 10.0, 20.0])
		self.assertEqual(calc.ncd_percent("0,10,20,30", 2), 20.0)
		self.assertEqual(calc.ncd_percent("0,10,20,30", 9), 30.0)
		with self.assertRaises(ValueError):
			calc.parse_scale("0,abc")
		with self.assertRaises(ValueError):
			calc.parse_scale("0,120")

	def test_step_back(self):
		self.assertEqual(calc.next_claim_free_years(3, 0, 2), 4)
		self.assertEqual(calc.next_claim_free_years(3, 1, 2), 1)
		self.assertEqual(calc.next_claim_free_years(1, 2, 2), 0)


class TestRating(UnitTestCase):
	def test_factor_bands_first_match_per_variable(self):
		r = calc.factor_loading(FACTORS, {"Insured Age": 22, "Zone": "metro", "Prior Claims": 0})
		self.assertEqual(r["percent"], 35)
		self.assertEqual([a["variable"] for a in r["applied"]], ["Insured Age", "Zone"])
		self.assertEqual(r["referrals"], [])

	def test_factor_referral_and_open_band(self):
		r = calc.factor_loading(FACTORS, {"Insured Age": 70, "Prior Claims": 3})
		self.assertEqual(r["percent"], 35)
		self.assertEqual(len(r["referrals"]), 2)

	def test_missing_values_are_skipped(self):
		self.assertEqual(calc.factor_loading(FACTORS, {"Zone": ""})["percent"], 0)

	def test_coverage_limits(self):
		self.assertEqual(calc.coverage_limit(COVERAGES[0], 20000), 20000)
		self.assertEqual(calc.coverage_limit(COVERAGES[1], 20000), 50000)
		self.assertEqual(calc.coverage_limit(COVERAGES[2], 20000), 2000)

	def test_rate_quote_full_chain(self):
		r = calc.rate_quote(
			COVERAGES,
			20000,
			FACTORS,
			{"Insured Age": 22, "Zone": "Metro"},
			ncd_pct=20,
			uw_loading_pct=10,
			instalment_loading_pct=5,
			policy_fee=25,
			tax_pct=10,
		)
		# OD 500 + TPL 150 (PA not selected)
		self.assertEqual(r["base_premium"], 650)
		self.assertEqual(len(r["coverages"]), 2)
		self.assertEqual(r["factor_amount"], 227.5)  # +35%
		self.assertEqual(r["ncd_amount"], 175.5)  # 20% of 877.50
		self.assertEqual(r["uw_amount"], 70.2)  # 10% of 702
		self.assertEqual(r["instalment_loading"], 38.61)  # 5% of 772.20
		self.assertEqual(r["net_premium"], 810.81)
		self.assertEqual(r["premium_tax"], 83.58)  # 10% of 835.81
		self.assertEqual(r["gross_premium"], 919.39)
		self.assertFalse(r["minimum_applied"])

	def test_minimum_premium_and_short_term(self):
		r = calc.rate_quote(COVERAGES[:1], 10000, term_months=6, min_premium=200)
		self.assertEqual(r["base_premium"], 125)
		self.assertEqual(r["net_premium"], 200)
		self.assertTrue(r["minimum_applied"])

	def test_referral_reasons(self):
		self.assertEqual(calc.referral_reasons(50000, 100000, 500000), [])
		self.assertEqual(len(calc.referral_reasons(150000, 100000, 500000)), 1)
		self.assertIn("maximum", calc.referral_reasons(600000, 100000, 500000)[0])

	def test_renewal_adjustments(self):
		clean = calc.renewal_adjustments(0, 2, 2, 15, 0, 150)
		self.assertEqual((clean["claim_free_years"], clean["loading_percent"], clean["refer"]), (3, 0, False))
		bad = calc.renewal_adjustments(2, 3, 2, 15, 180.0, 150)
		self.assertEqual((bad["claim_free_years"], bad["loading_percent"], bad["refer"]), (0, 30, True))


class TestInstalments(UnitTestCase):
	def test_equal_instalments_put_cents_on_the_last(self):
		rows = calc.instalment_schedule(date(2026, 1, 31), 1000, 3, "Monthly")
		self.assertEqual([r["amount"] for r in rows], [333.33, 333.33, 333.34])
		self.assertEqual(
			[r["due_date"] for r in rows], [date(2026, 1, 31), date(2026, 2, 28), date(2026, 3, 31)]
		)

	def test_deposit_and_quarterly(self):
		rows = calc.instalment_schedule(date(2026, 1, 1), 1200, 4, "Quarterly", deposit_pct=40)
		self.assertEqual([r["amount"] for r in rows], [480, 240, 240, 240])
		self.assertEqual(rows[-1]["due_date"], date(2026, 10, 1))

	def test_bad_schedule(self):
		with self.assertRaises(ValueError):
			calc.instalment_schedule(date(2026, 1, 1), 100, 0)
		with self.assertRaises(ValueError):
			calc.instalment_schedule(date(2026, 1, 1), 100, 2, "Weekly")

	ROWS: ClassVar[list[dict]] = [
		{"due_date": date(2026, 1, 1), "amount": 100, "paid_amount": 100},
		{"due_date": date(2026, 4, 1), "amount": 100, "paid_amount": 40},
		{"due_date": date(2026, 7, 1), "amount": 100, "paid_amount": 0},
	]

	def test_paid_to_date(self):
		self.assertEqual(calc.paid_to_date(date(2026, 12, 31), self.ROWS), date(2026, 3, 31))
		self.assertIsNone(calc.paid_to_date(date(2026, 12, 31), [{**self.ROWS[0], "paid_amount": 0}]))
		all_paid = [{**r, "paid_amount": 100} for r in self.ROWS]
		self.assertEqual(calc.paid_to_date(date(2026, 12, 31), all_paid), date(2026, 12, 31))

	def test_policy_state(self):
		start, end = date(2026, 1, 1), date(2026, 12, 31)
		self.assertEqual(calc.policy_state(date(2026, 3, 15), start, end, self.ROWS, 30), ("Active", None))
		self.assertEqual(calc.policy_state(date(2026, 4, 20), start, end, self.ROWS, 30)[0], "In Grace")
		self.assertEqual(
			calc.policy_state(date(2026, 5, 2), start, end, self.ROWS, 30), ("Lapsed", date(2026, 4, 1))
		)
		self.assertEqual(calc.policy_state(date(2027, 1, 1), start, end, self.ROWS, 30)[0], "Expired")

	def test_instalment_due_today_is_not_overdue(self):
		start, end = date(2026, 7, 1), date(2027, 6, 30)
		rows = [{"due_date": start, "amount": 100, "paid_amount": 0}]
		self.assertEqual(calc.policy_state(start, start, end, rows, 30), ("Active", None))
		self.assertEqual(calc.policy_state(date(2026, 7, 2), start, end, rows, 30), ("In Grace", start))


class TestMidTermChanges(UnitTestCase):
	START, END = date(2026, 1, 1), date(2026, 12, 31)

	def test_endorsement_pro_rata(self):
		self.assertEqual(calc.unexpired_fraction(self.START, self.END, self.START), 1)
		# 1 July: 184 of 365 days left
		self.assertEqual(calc.endorsement_adjustment(1000, 1365, self.START, self.END, date(2026, 7, 1)), 184)
		self.assertEqual(
			calc.endorsement_adjustment(1365, 1000, self.START, self.END, date(2026, 7, 1)), -184
		)

	def test_short_rate_table(self):
		table = [
			{"months_in_force": 1, "retained_percent": 20},
			{"months_in_force": 3, "retained_percent": 40},
		]
		self.assertEqual(calc.short_rate_retained(table, 1), 20)
		self.assertEqual(calc.short_rate_retained(table, 2), 40)
		self.assertEqual(calc.short_rate_retained(table, 4), 100)

	def test_pro_rata_cancellation_refunds_unearned_less_fee(self):
		r = calc.cancellation(1095, 1095, self.START, self.END, date(2026, 7, 1), fee=20)
		self.assertEqual(r["earned"], 543)  # 181 days of 365
		self.assertEqual(r["fee"], 20)
		self.assertEqual(r["adjustment"], -532)

	def test_cancellation_with_unbilled_instalments_can_owe(self):
		# only the first quarter was billed, but more than a quarter has been on cover
		r = calc.cancellation(1200, 300, self.START, self.END, date(2026, 6, 1))
		self.assertGreater(r["adjustment"], 0)
		self.assertEqual(r["fee"], 0)

	def test_short_rate_keeps_at_least_pro_rata(self):
		table = [
			{"months_in_force": 3, "retained_percent": 40},
			{"months_in_force": 6, "retained_percent": 70},
		]
		r = calc.cancellation(1000, 1000, self.START, self.END, date(2026, 2, 15), "Short Rate", table)
		self.assertEqual(r["earned"], 400)
		late = calc.cancellation(1000, 1000, self.START, self.END, date(2026, 12, 1), "Short Rate", table)
		self.assertEqual(late["earned"], 1000)

	def test_earned_with_mid_term_changes(self):
		# 365 premium from 1 Jan, +365 a year from 1 July (charged 184), cancelled 1 October
		earned = calc.earned_with_changes(
			365, self.START, self.END, date(2026, 10, 1), [(date(2026, 7, 1), 365)]
		)
		self.assertEqual(earned, 273 + 92)
		r = calc.cancellation(365, 365 + 184, self.START, self.END, date(2026, 10, 1), pro_rata_earned=earned)
		self.assertEqual(r["adjustment"], -184)

	def test_no_refund_after_a_paid_claim(self):
		r = calc.cancellation(1000, 1000, self.START, self.END, date(2026, 3, 1), claims_paid=500)
		self.assertEqual((r["earned"], r["adjustment"]), (1000, 0))


class TestClaims(UnitTestCase):
	def test_cover_checks(self):
		ok = calc.cover_checks(
			date(2026, 5, 1),
			date(2026, 5, 3),
			date(2026, 1, 1),
			date(2026, 12, 31),
			0,
			date(2026, 6, 30),
			30,
			30,
		)
		self.assertEqual(ok, {"blocking": [], "warnings": []})
		outside = calc.cover_checks(date(2027, 2, 1), date(2027, 2, 2), date(2026, 1, 1), date(2026, 12, 31))
		self.assertEqual(len(outside["blocking"]), 1)
		waiting = calc.cover_checks(
			date(2026, 1, 10), date(2026, 1, 11), date(2026, 1, 1), date(2026, 12, 31), 30, date(2026, 3, 31)
		)
		self.assertIn("waiting period", waiting["blocking"][0])

	def test_cover_checks_unpaid_and_late(self):
		r = calc.cover_checks(
			date(2026, 6, 15),
			date(2026, 8, 1),
			date(2026, 1, 1),
			date(2026, 12, 31),
			0,
			date(2026, 3, 31),
			30,
			30,
		)
		self.assertEqual(len(r["blocking"]), 1)
		self.assertEqual(len(r["warnings"]), 1)
		self.assertIn(
			"No premium",
			calc.cover_checks(
				date(2026, 3, 1), date(2026, 3, 1), date(2026, 1, 1), date(2026, 12, 31), 0, None, 30
			)["blocking"][0],
		)

	def test_settlement(self):
		r = calc.settlement(10000, deductible=500, deductible_pct=10, co_insurance_pct=20)
		self.assertEqual((r["deductible"], r["co_insurance"], r["payable"]), (1000, 1800, 7200))
		capped = calc.settlement(10000, deductible=500, limit_left=4000)
		self.assertEqual(capped["payable"], 4000)
		self.assertTrue(capped["capped"])
		self.assertEqual(calc.settlement(300, deductible=500)["payable"], 0)

	def test_fraud_score(self):
		clean, flags = calc.fraud_score(
			{"days_since_inception": 200, "days_to_expiry": 100, "claimed_to_sum_insured": 0.1}
		)
		self.assertEqual((clean, flags), (0, []))
		score, flags = calc.fraud_score(
			{
				"days_since_inception": 12,
				"reporting_delay_days": 40,
				"prior_claims_12m": 4,
				"claimed_to_sum_insured": 0.95,
				"days_since_cover_increase": 20,
				"premium_overdue": True,
				"claimed_amount": 10000,
				"no_documents": True,
			}
		)
		self.assertEqual(score, 100)
		self.assertEqual(len(flags), 8)


class TestMoney(UnitTestCase):
	def test_allocate_oldest_first(self):
		invoices = [
			{"name": "B", "due_date": date(2026, 2, 1), "outstanding": 100},
			{"name": "A", "due_date": date(2026, 1, 1), "outstanding": 100},
		]
		rows, left = calc.allocate_oldest_first(150, invoices)
		self.assertEqual(
			rows, [{"invoice": "A", "allocated_amount": 100}, {"invoice": "B", "allocated_amount": 50}]
		)
		self.assertEqual(left, 0)
		self.assertEqual(calc.allocate_oldest_first(250, invoices)[1], 50)

	def test_premium_basis_and_status(self):
		self.assertEqual(calc.premium_basis(550, 1000, 1100), 500)
		self.assertEqual(calc.premium_basis(10, 0, 0), 0)
		today = date(2026, 5, 1)
		self.assertEqual(calc.invoice_status(100, 0, date(2026, 4, 1), today), "Paid")
		self.assertEqual(calc.invoice_status(100, 100, date(2026, 4, 1), today), "Overdue")
		self.assertEqual(calc.invoice_status(100, 40, date(2026, 6, 1), today), "Partly Paid")
		self.assertEqual(calc.invoice_status(-50, -50, date(2026, 6, 1), today), "Refund Due")
		self.assertEqual(calc.invoice_status(-50, 0, date(2026, 6, 1), today), "Refunded")

	def test_ageing(self):
		self.assertEqual(
			[calc.ageing_bucket(d) for d in (0, 5, 45, 75, 200)],
			["Not Due", "1-30", "31-60", "61-90", "Over 90"],
		)


class TestReserving(UnitTestCase):
	def test_earned_and_unearned(self):
		start, end = date(2026, 1, 1), date(2026, 12, 31)
		self.assertAlmostEqual(calc.earned_share(start, end, date(2026, 1, 1), date(2026, 3, 31)), 90 / 365)
		self.assertEqual(calc.earned_share(start, end, date(2027, 1, 1), date(2027, 3, 31)), 0)
		self.assertEqual(calc.unearned_premium(365, start, end, date(2026, 12, 1)), 30)
		self.assertEqual(calc.unearned_premium(365, start, end, date(2025, 12, 1)), 365)
		self.assertEqual(calc.unearned_premium(365, start, end, end), 0)

	def test_loss_ratio(self):
		self.assertEqual(calc.loss_ratio(650, 1000), 65.0)
		self.assertIsNone(calc.loss_ratio(10, 0))

	def test_chain_ladder(self):
		triangle = {
			2023: calc.cumulative([100, 50, 25]),
			2024: calc.cumulative([120, 60]),
			2025: calc.cumulative([150]),
		}
		r = calc.chain_ladder(triangle)
		self.assertEqual(r["factors"], [1.5, 1.1667])
		rows = {row["origin"]: row for row in r["rows"]}
		self.assertEqual(rows[2023]["reserve"], 0)
		self.assertEqual(rows[2024]["ultimate"], 210)
		self.assertEqual(rows[2025]["ultimate"], 262.5)
		self.assertEqual(rows[2025]["cdf"], 1.75)


class TestMisc(UnitTestCase):
	def test_shares(self):
		self.assertIsNone(calc.shares_problem([60, 40]))
		self.assertIsNone(calc.shares_problem([]))
		self.assertIn("90", calc.shares_problem([50, 40]))

	def test_verification_code_is_stable_and_keyed(self):
		a = calc.verification_code("POL-2026-00001", "s1")
		self.assertEqual(a, calc.verification_code("POL-2026-00001", "s1"))
		self.assertNotEqual(a, calc.verification_code("POL-2026-00001", "s2"))
		self.assertRegex(a, r"^[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{4}$")
