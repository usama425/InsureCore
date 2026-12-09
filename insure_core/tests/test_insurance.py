"""Integration tests: run on a site with `bench --site test_site run-tests --app insure_core`."""

import frappe
from frappe.utils import add_days, flt, nowdate

try:
	from frappe.tests import IntegrationTestCase as TestCase
except ImportError:  # Frappe 15 and 14
	from frappe.tests.utils import FrappeTestCase as TestCase

from insure_core.utils import billing, claims, policies, underwriting
from insure_core.utils.settings import SETTINGS, clear_cache

PRODUCT = "Test Motor"


def make_product():
	if frappe.db.exists("Insure Product", PRODUCT):
		return PRODUCT
	doc = frappe.get_doc(
		{
			"doctype": "Insure Product",
			"product_name": PRODUCT,
			"product_code": "TMOT",
			"line": "Motor",
			"term_months": 12,
			"auto_accept_limit": 50000,
			"max_sum_insured": 200000,
			"commission_percent": 10,
			"cancellation_method": "Pro Rata",
			"cancellation_fee": 0,
			"coverages": [
				{
					"coverage_code": "OD",
					"coverage_name": "Own Damage",
					"is_mandatory": 1,
					"rate_type": "Percent of Sum Insured",
					"rate": 3,
					"limit_percent": 100,
					"deductible": 200,
				},
				{
					"coverage_code": "TPL",
					"coverage_name": "Third Party",
					"is_mandatory": 1,
					"rate_type": "Flat",
					"rate": 100,
					"limit_amount": 50000,
				},
				{
					"coverage_code": "PA",
					"coverage_name": "Personal Accident",
					"rate_type": "Flat",
					"rate": 50,
					"limit_amount": 5000,
				},
			],
			"rating_factors": [{"variable": "Zone", "zone": "Metro", "loading_percent": 10}],
		}
	)
	doc.insert(ignore_permissions=True)
	return doc.name


def make_holder(name="Test Holder", agent=None):
	existing = frappe.db.get_value("Insure Policyholder", {"holder_name": name}, "name")
	if existing:
		return existing
	return (
		frappe.get_doc(
			{
				"doctype": "Insure Policyholder",
				"holder_name": name,
				"date_of_birth": "1990-01-01",
				"email": name.lower().replace(" ", ".") + "@example.com",
				"agent": agent,
			}
		)
		.insert(ignore_permissions=True)
		.name
	)


def make_agent(name="Test Agent", user=None):
	existing = frappe.db.get_value("Insure Agent", {"agent_name": name}, "name")
	if existing:
		return existing
	return (
		frappe.get_doc({"doctype": "Insure Agent", "agent_name": name, "user": user})
		.insert(ignore_permissions=True)
		.name
	)


def make_quote(sum_insured=20000, zone="Metro", plan=None, holder=None, agent=None, start=None):
	doc = frappe.get_doc(
		{
			"doctype": "Insure Quote",
			"policyholder": holder or make_holder(),
			"agent": agent,
			"product": make_product(),
			"start_date": start or nowdate(),
			"sum_insured": sum_insured,
			"rating_zone": zone,
			"instalment_plan": plan,
		}
	)
	doc.insert(ignore_permissions=True)
	return doc


def make_policy(**kwargs):
	quote = make_quote(**kwargs)
	underwriting.issue(quote)
	underwriting.accept(quote)
	policy = frappe.get_doc("Insure Policy", policies.make_policy(quote))
	policy.submit()
	return frappe.get_doc("Insure Policy", policy.name)


def pay_all(policy):
	for inv in frappe.get_all(
		"Insure Premium Invoice",
		filters={"policy": policy.name, "docstatus": 1, "outstanding_amount": (">", 0)},
		fields=["name", "outstanding_amount", "policyholder"],
	):
		receipt = frappe.get_doc(
			{
				"doctype": "Insure Premium Receipt",
				"policyholder": inv.policyholder,
				"mode_of_payment": "Cash",
				"amount": inv.outstanding_amount,
			}
		)
		receipt.insert(ignore_permissions=True)
		receipt.submit()


class InsureTestCase(TestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		settings = frappe.get_doc(SETTINGS)
		settings.update(
			{"policy_fee": 20, "premium_tax_percent": 10, "grace_days": 30, "adjuster_approval_limit": 0}
		)
		settings.flags.ignore_permissions = True
		settings.save()
		clear_cache()
		self.addCleanup(clear_cache)
		# lets the tests issue policies that started in the past (as the demo data does)
		frappe.flags.in_insure_demo = True
		self.addCleanup(setattr, frappe.flags, "in_insure_demo", False)


class TestQuotes(InsureTestCase):
	def test_quote_is_rated_from_the_product(self):
		quote = make_quote()
		# OD 600 + TPL 100 + PA 50 = 750, +10% Metro = 825; fee 20; tax 10% of 845
		self.assertEqual(flt(quote.base_premium), 750)
		self.assertEqual(flt(quote.net_premium), 825)
		self.assertEqual(flt(quote.gross_premium), 929.5)
		self.assertEqual(len(quote.coverages), 3)

	def test_mandatory_coverage_cannot_be_dropped(self):
		quote = make_quote()
		next(r for r in quote.coverages if r.coverage_code == "OD").selected = 0
		with self.assertRaises(frappe.ValidationError):
			quote.save()

	def test_large_risk_is_referred_and_approved_with_loading(self):
		quote = make_quote(sum_insured=80000)
		self.assertEqual(underwriting.issue(quote), "Referred")
		referral = frappe.get_doc("Insure Referral", {"quote": quote.name, "status": "Open"})
		quote = underwriting.decide_referral(referral, "Approved", loading=15, conditions="Tracker fitted")
		self.assertEqual(quote.status, "Quoted")
		self.assertEqual(flt(quote.underwriter_loading_percent), 15)
		self.assertIn("Tracker", quote.special_conditions)


class TestPolicies(InsureTestCase):
	def test_issue_builds_instalments_and_invoices_the_first(self):
		policy = make_policy(plan="Quarterly")
		self.assertEqual(len(policy.instalments), 4)
		self.assertAlmostEqual(sum(flt(r.amount) for r in policy.instalments), flt(policy.gross_premium), 2)
		self.assertTrue(policy.instalments[0].invoice)
		self.assertTrue(policy.verification_code)
		self.assertEqual(frappe.db.get_value("Insure Quote", policy.quote, "status"), "Converted")

	def test_payment_marks_paid_and_earns_commission(self):
		agent = make_agent()
		holder = make_holder("Paying Holder", agent)
		policy = make_policy(holder=holder, agent=agent)
		pay_all(policy)
		policy.reload()
		self.assertEqual(flt(policy.outstanding_amount), 0)
		self.assertEqual(str(policy.paid_to_date), str(policy.end_date))
		commission = frappe.get_all("Insure Commission", filters={"policy": policy.name}, pluck="amount")
		self.assertAlmostEqual(flt(sum(commission)), flt(policy.net_premium) * 0.10, places=2)

	def test_unpaid_instalment_goes_into_grace_then_lapses(self):
		policy = make_policy(plan="Quarterly", start=add_days(nowdate(), -100))
		self.assertEqual(policies.refresh(policy.name), "Lapsed")
		self.assertEqual(policies.refresh(policy.name, add_days(policy.start_date, 10)), "In Grace")

	def test_endorsement_charges_and_cancellation_refunds(self):
		policy = make_policy()
		pay_all(policy)
		raise_si = frappe.get_doc(
			{
				"doctype": "Insure Endorsement",
				"policy": policy.name,
				"endorsement_type": "Change Sum Insured",
				"effective_date": nowdate(),
				"new_sum_insured": 30000,
			}
		)
		raise_si.insert()
		raise_si.submit()
		self.assertGreater(flt(raise_si.premium_adjustment), 0)
		self.assertTrue(frappe.db.get_value("Insure Endorsement", raise_si.name, "premium_invoice"))
		self.assertEqual(flt(frappe.db.get_value("Insure Policy", policy.name, "sum_insured")), 30000)
		pay_all(policy)
		cancel = frappe.get_doc(
			{
				"doctype": "Insure Endorsement",
				"policy": policy.name,
				"endorsement_type": "Cancellation",
				"effective_date": add_days(nowdate(), 1),
			}
		)
		cancel.insert()
		cancel.submit()
		self.assertLess(flt(cancel.premium_adjustment), 0)
		self.assertEqual(frappe.db.get_value("Insure Policy", policy.name, "status"), "Cancelled")
		refund = frappe.get_doc("Insure Premium Invoice", cancel.premium_invoice)
		self.assertEqual(refund.status, "Refund Due")

	def test_cancelling_the_endorsement_restores_the_policy(self):
		policy = make_policy()
		e = frappe.get_doc(
			{
				"doctype": "Insure Endorsement",
				"policy": policy.name,
				"endorsement_type": "Add or Remove Coverage",
				"effective_date": nowdate(),
				"coverages": [{"action": "Remove", "coverage_code": "PA"}],
			}
		)
		e.insert()
		e.submit()
		self.assertNotIn(
			"PA", [c.coverage_code for c in frappe.get_doc("Insure Policy", policy.name).coverages]
		)
		e.cancel()
		restored = frappe.get_doc("Insure Policy", policy.name)
		self.assertIn("PA", [c.coverage_code for c in restored.coverages])
		self.assertEqual(flt(restored.net_premium), flt(policy.net_premium))


class TestClaims(InsureTestCase):
	def claim(self, policy, amount=3000, items=((2500, 2500), (500, 300))):
		doc = frappe.get_doc(
			{
				"doctype": "Insure Claim",
				"policy": policy.name,
				"coverage_code": "OD",
				"loss_date": nowdate(),
				"cause": "Collision",
				"description": "Hit a pole",
				"claimed_amount": amount,
				"items": [
					{"description": f"Item {i}", "claimed": c, "assessed": a}
					for i, (c, a) in enumerate(items)
				],
			}
		)
		doc.insert()
		return doc

	def test_claim_is_settled_and_reserve_history_kept(self):
		policy = make_policy()
		pay_all(policy)
		claim = self.claim(policy)
		self.assertEqual(flt(claim.reserve_amount), 3000)
		claims.act(claim, "start")
		claims.act(claim, "assess")
		claim.reload()
		self.assertEqual(claim.status, "Approved")
		self.assertEqual(flt(claim.approved_amount), 2600)  # 2800 assessed - 200 deductible
		payment = frappe.get_doc(
			{"doctype": "Insure Claim Payment", "claim": claim.name, "payee_name": "Garage", "amount": 2600}
		)
		payment.insert()
		payment.submit()
		claim.reload()
		self.assertEqual(claim.status, "Settled")
		self.assertEqual(flt(claim.reserve_amount), 0)
		reasons = frappe.get_all(
			"Insure Claim Reserve", filters={"claim": claim.name}, pluck="reason", order_by="creation asc"
		)
		self.assertEqual(reasons, ["Initial", "Assessment", "Payment"])
		self.assertGreater(flt(frappe.db.get_value("Insure Policy", policy.name, "loss_ratio")), 0)

	def test_loss_before_the_premium_is_paid_cannot_be_assessed(self):
		policy = make_policy(plan="Quarterly", start=add_days(nowdate(), -60))
		claim = self.claim(policy)
		claims.act(claim, "start")
		with self.assertRaises(frappe.ValidationError):
			claims.act(claim, "assess")

	def test_payment_cannot_exceed_settlement(self):
		policy = make_policy()
		pay_all(policy)
		claim = self.claim(policy)
		claims.act(claim, "start")
		claims.act(claim, "assess")
		payment = frappe.get_doc(
			{"doctype": "Insure Claim Payment", "claim": claim.name, "payee_name": "Garage", "amount": 99999}
		)
		with self.assertRaises(frappe.ValidationError):
			payment.insert()


class TestAgentAccess(InsureTestCase):
	def test_agent_sees_only_their_policies(self):
		user = "insure.agent@example.com"
		if not frappe.db.exists("User", user):
			frappe.get_doc(
				{"doctype": "User", "email": user, "first_name": "Agent", "send_welcome_email": 0}
			).insert(ignore_permissions=True)
		mine = make_agent("Agent With User", user)
		other = make_agent("Other Agent")
		own = make_policy(holder=make_holder("Holder A", mine), agent=mine)
		theirs = make_policy(holder=make_holder("Holder B", other), agent=other)
		frappe.set_user(user)
		try:
			visible = frappe.get_list("Insure Policy", pluck="name")
			self.assertIn(own.name, visible)
			self.assertNotIn(theirs.name, visible)
		finally:
			frappe.set_user("Administrator")


class TestBilling(InsureTestCase):
	def test_refund_is_set_against_unpaid_premium(self):
		policy = make_policy(plan="Quarterly")
		billing.invoice_due_instalments(policy, today=policy.instalments[1].due_date)
		e = frappe.get_doc(
			{
				"doctype": "Insure Endorsement",
				"policy": policy.name,
				"endorsement_type": "Add or Remove Coverage",
				"effective_date": nowdate(),
				"coverages": [{"action": "Remove", "coverage_code": "PA"}],
			}
		)
		e.insert()
		e.submit()
		refund = frappe.get_doc("Insure Premium Invoice", e.premium_invoice)
		self.assertEqual(flt(refund.outstanding_amount), 0)
		self.assertTrue(
			frappe.db.exists(
				"Insure Premium Receipt",
				{"mode_of_payment": "Credit Note", "reference_no": refund.name, "docstatus": 1},
			)
		)
