"""Sample data made through InsureCore's real flows, with ten months of history.

Three products (motor, home, family health) with coverages, rating factors and a short-rate table; two
agents; eight policyholders who are quoted, accept and are issued policies, some paying in instalments;
premiums paid on time, one paid late and one not paid at all (the policy lapses); a sum insured raised
by endorsement; claims settled with a salvage recovery, rejected, and waiting for assessment; a large
risk waiting for an underwriter; and a commission statement for the agent.
"""

import zlib

import frappe
from frappe import _
from frappe.utils import add_days, getdate, nowdate

from insure_core.utils import billing, claims, policies, underwriting
from insure_core.utils.settings import SETTINGS, clear_cache

PRODUCTS = [
	{
		"product_name": "Private Motor",
		"product_code": "PMOT",
		"line": "Motor",
		"sell_online": 1,
		"min_premium": 300,
		"auto_accept_limit": 60000,
		"max_sum_insured": 250000,
		"commission_percent": 10,
		"renewal_commission_percent": 7.5,
		"claim_loading_percent": 10,
		"max_loss_ratio_percent": 120,
		"cancellation_method": "Short Rate",
		"cancellation_fee": 25,
		"coverages": [
			("OD", "Own Damage", 1, "Percent of Sum Insured", 3.0, 100, 0, 250),
			("TPL", "Third Party Liability", 1, "Flat", 180, 0, 100000, 0),
			("THF", "Theft", 0, "Percent of Sum Insured", 0.6, 100, 0, 250),
			("PA", "Personal Accident (Driver)", 0, "Flat", 40, 0, 10000, 0),
			("RSA", "Roadside Assistance", 0, "Flat", 25, 0, 1000, 0),
		],
		"factors": [
			("Insured Age", 18, 24, None, 30, 0),
			("Insured Age", 25, 65, None, 0, 0),
			("Insured Age", 66, 0, None, 15, 1),
			("Risk Age", 0, 3, None, -5, 0),
			("Risk Age", 11, 0, None, 15, 0),
			("Zone", 0, 0, "Metro", 10, 0),
			("Zone", 0, 0, "Rural", -5, 0),
			("Prior Claims", 2, 0, None, 25, 1),
		],
		"short_rate": [(1, 20), (2, 30), (3, 40), (4, 50), (6, 70), (8, 80), (10, 90)],
	},
	{
		"product_name": "Home Shield",
		"product_code": "HOME",
		"line": "Property",
		"sell_online": 1,
		"min_premium": 150,
		"auto_accept_limit": 750000,
		"commission_percent": 15,
		"renewal_commission_percent": 10,
		"coverages": [
			("BLD", "Buildings", 1, "Percent of Sum Insured", 0.15, 100, 0, 500),
			("CNT", "Contents", 0, "Percent of Sum Insured", 0.35, 30, 0, 250),
			("LIAB", "Occupier's Liability", 0, "Flat", 60, 0, 250000, 0),
			("ALT", "Alternative Accommodation", 0, "Flat", 30, 0, 20000, 0),
		],
		"factors": [("Risk Age", 30, 0, None, 10, 0), ("Zone", 0, 0, "Flood Plain", 25, 1)],
	},
	{
		"product_name": "Family Health",
		"product_code": "HLTF",
		"line": "Health",
		"min_premium": 400,
		"waiting_period_days": 30,
		"ncd_scale": "0,5,10",
		"commission_percent": 8,
		"coverages": [
			("IP", "Inpatient", 1, "Percent of Sum Insured", 4.0, 100, 0, 0),
			("OP", "Outpatient", 0, "Flat", 250, 0, 2000, 0),
			("MAT", "Maternity", 0, "Flat", 150, 0, 5000, 0),
		],
		"factors": [
			("Insured Age", 0, 30, None, -10, 0),
			("Insured Age", 51, 65, None, 40, 0),
			("Insured Age", 66, 0, None, 80, 1),
		],
	},
]
AGENTS = [
	("Sara Malik", "Agent", 0, []),
	("Northgate Brokers", "Broker", 0, [("Private Motor", 12.5, 8), ("Home Shield", 17.5, 12)]),
]
# name, birth date, city, agent index (or None)
HOLDERS = [
	("Ayesha Khan", "1988-04-12", "Lahore", 0),
	("Bilal Ahmed", "2002-09-30", "Karachi", 1),
	("Carmen Diaz", "1975-01-22", "Islamabad", None),
	("Daniel Okafor", "1959-11-05", "Lahore", 1),
	("Elif Yilmaz", "1993-06-18", "Karachi", 0),
	("Farhan Qureshi", "1981-03-09", "Multan", None),
	("Grace Lee", "1996-12-01", "Islamabad", 0),
	("Hamza Siddiqui", "1970-07-25", "Lahore", 1),
]


def load() -> dict:
	if frappe.db.exists("Insure Product", "Private Motor"):
		frappe.throw(_("The demo data is already loaded."))
	frappe.flags.in_insure_demo = True
	try:
		setup_settings()
		for p in PRODUCTS:
			make_product(p)
		agents = [make_agent(*a) for a in AGENTS]
		holders = [
			make_holder(name, dob, city, agents[i] if i is not None else None)
			for name, dob, city, i in HOLDERS
		]
		made = make_book(holders)
		policies.refresh_all()
		billing.refresh_overdue()
		for agent in agents:
			billing.refresh_agent(agent)
	finally:
		frappe.flags.in_insure_demo = False
	clear_cache()
	return made


def setup_settings():
	s = frappe.get_doc(SETTINGS)
	s.update(
		{
			"policy_fee": 25,
			"premium_tax_percent": 5,
			"grace_days": 30,
			"adjuster_approval_limit": 5000,
			"claims_email": s.claims_email or "claims@example.com",
		}
	)
	s.flags.ignore_permissions = True
	s.save()
	clear_cache()


def make_product(p: dict) -> str:
	doc = frappe.new_doc("Insure Product")
	doc.update({k: v for k, v in p.items() if k not in ("coverages", "factors", "short_rate")})
	doc.terms = (
		"<p>"
		+ _(
			"Sample policy wording for {0}. Cover is subject to the schedule, the deductibles and the exclusions agreed with the policyholder."
		).format(p["product_name"])
		+ "</p>"
	)
	for code, name, mandatory, rate_type, rate, limit_pct, limit_amount, deductible in p["coverages"]:
		doc.append(
			"coverages",
			{
				"coverage_code": code,
				"coverage_name": name,
				"is_mandatory": mandatory,
				"rate_type": rate_type,
				"rate": rate,
				"limit_percent": limit_pct,
				"limit_amount": limit_amount,
				"deductible": deductible,
				"co_insurance_percent": 20 if code == "OP" else 0,
			},
		)
	for variable, low, high, zone, loading, refer in p.get("factors", []):
		doc.append(
			"rating_factors",
			{
				"variable": variable,
				"from_value": low,
				"to_value": high,
				"zone": zone,
				"loading_percent": loading,
				"refer": refer,
			},
		)
	for months, kept in p.get("short_rate", []):
		doc.append("short_rate_table", {"months_in_force": months, "retained_percent": kept})
	doc.insert(ignore_permissions=True)
	return doc.name


def make_agent(name, kind, override, rates) -> str:
	doc = frappe.get_doc(
		{
			"doctype": "Insure Agent",
			"agent_name": name,
			"agent_type": kind,
			"commission_percent": override,
			"licence_no": f"LIC-{zlib.crc32(name.encode()) % 100000:05d}",
			"licence_expiry": add_days(nowdate(), 400),
			"email": name.lower().replace(" ", ".") + "@example.com",
			"rates": [{"product": p, "commission_percent": c, "renewal_percent": r} for p, c, r in rates],
		}
	)
	doc.insert(ignore_permissions=True)
	return doc.name


def make_holder(name, dob, city, agent) -> str:
	doc = frappe.get_doc(
		{
			"doctype": "Insure Policyholder",
			"holder_type": "Individual",
			"holder_name": name,
			"date_of_birth": dob,
			"city": city,
			"email": name.lower().replace(" ", ".") + "@example.com",
			"mobile": "+92 300 " + str(zlib.crc32(name.encode()) % 10000000).zfill(7),
			"id_type": "National ID",
			"id_number": f"35202-{zlib.crc32(name.encode()) % 10000000:07d}-1",
			"kyc_status": "Verified",
			"agent": agent,
		}
	)
	doc.insert(ignore_permissions=True)
	return doc.name


def quote(holder, product, start, sum_insured, items, zone=None, plan=None, claim_free=0, skip=()) -> object:
	doc = frappe.get_doc(
		{
			"doctype": "Insure Quote",
			"policyholder": holder,
			"agent": frappe.db.get_value("Insure Policyholder", holder, "agent"),
			"product": product,
			"quote_date": min(getdate(start), getdate(nowdate())),
			"start_date": start,
			"sum_insured": sum_insured,
			"rating_zone": zone,
			"claim_free_years": claim_free,
			"instalment_plan": plan,
			"risk_items": [
				{"item_type": t, "description": d, "identifier": i, "year_made": y, "value": v}
				for t, d, i, y, v in items
			],
		}
	)
	doc.insert(ignore_permissions=True)
	for row in doc.coverages:
		if row.coverage_code in skip and not row.is_mandatory:
			row.selected = 0
	doc.save(ignore_permissions=True)
	underwriting.issue(doc)
	return doc


def issue(q) -> object:
	underwriting.accept(q)
	name = policies.make_policy(q)
	policy = frappe.get_doc("Insure Policy", name)
	policy.flags.ignore_permissions = True
	policy.submit()
	return frappe.get_doc("Insure Policy", name)


def pay(policy, upto=None, late_days=0) -> None:
	"""Pay the policy's invoices due up to `upto`, each on its due date (plus `late_days`)."""
	for inv in frappe.get_all(
		"Insure Premium Invoice",
		filters={
			"policy": policy.name,
			"docstatus": 1,
			"outstanding_amount": (">", 0),
			"due_date": ("<=", upto or nowdate()),
		},
		fields=["name", "due_date", "outstanding_amount", "policyholder"],
		order_by="due_date asc",
	):
		receipt = frappe.get_doc(
			{
				"doctype": "Insure Premium Receipt",
				"policyholder": inv.policyholder,
				"posting_date": min(getdate(add_days(inv.due_date, late_days)), getdate(nowdate())),
				"mode_of_payment": "Bank Transfer",
				"reference_no": f"TRF-{inv.name[-5:]}",
				"amount": inv.outstanding_amount,
				"allocations": [{"invoice": inv.name, "allocated_amount": inv.outstanding_amount}],
			}
		)
		receipt.insert(ignore_permissions=True)
		receipt.submit()


def make_book(h) -> dict:
	today = nowdate()

	def ago(days):
		return add_days(today, -days)

	made = {"policies": [], "claims": []}

	motor1 = issue(
		quote(
			h[0],
			"Private Motor",
			ago(300),
			42000,
			[("Vehicle", "Toyota Corolla 1.6", "LEA-21-4471", 2021, 42000)],
			"Metro",
			claim_free=3,
		)
	)
	pay(motor1)
	motor2 = issue(
		quote(
			h[1],
			"Private Motor",
			ago(250),
			28000,
			[("Vehicle", "Suzuki Swift", "KHI-19-0932", 2019, 28000)],
			"Metro",
			"Quarterly",
		)
	)
	pay(motor2, late_days=12)
	home1 = issue(
		quote(
			h[2],
			"Home Shield",
			ago(200),
			480000,
			[("Building", "3-bedroom house", "House 14, F-7/2", 1998, 480000)],
			skip=("ALT",),
		)
	)
	pay(home1)
	health1 = issue(
		quote(
			h[3],
			"Family Health",
			ago(120),
			30000,
			[("Person", "Daniel Okafor and family", "4 members", None, 30000)],
			plan="Monthly (10 Instalments)",
		)
	)
	pay(health1, upto=ago(70))  # stops paying: the policy lapses
	motor3 = issue(
		quote(
			h[4],
			"Private Motor",
			ago(60),
			18500,
			[("Vehicle", "Honda City", "KHI-23-1188", 2023, 18500)],
			"Rural",
			"Half-Yearly",
			claim_free=1,
			skip=("RSA",),
		)
	)
	pay(motor3)
	home2 = issue(
		quote(
			h[5],
			"Home Shield",
			ago(20),
			260000,
			[("Building", "Apartment 5B", "Gulberg Heights", 2015, 260000)],
		)
	)
	made["policies"] += [p.name for p in (motor1, motor2, home1, health1, motor3, home2)]

	# a quote waiting for the customer, and a risk waiting for an underwriter
	quote(
		h[6],
		"Private Motor",
		add_days(today, 10),
		35000,
		[("Vehicle", "Kia Sportage", "ISB-24-7781", 2024, 35000)],
		"Metro",
	)
	quote(
		h[7],
		"Private Motor",
		add_days(today, 15),
		140000,
		[("Vehicle", "Mercedes C200", "LHR-22-0001", 2022, 140000)],
		"Metro",
	)

	# the sum insured of the house goes up mid-term
	endorsement = frappe.get_doc(
		{
			"doctype": "Insure Endorsement",
			"policy": home1.name,
			"endorsement_type": "Change Sum Insured",
			"effective_date": ago(60),
			"new_sum_insured": 560000,
			"reason": _("New kitchen and extension"),
		}
	)
	endorsement.insert(ignore_permissions=True)
	endorsement.submit()
	pay(frappe.get_doc("Insure Policy", home1.name))

	# a motor claim assessed, paid and partly recovered from the salvage
	c1 = claim(
		motor1,
		"OD",
		ago(150),
		"Collision at a junction",
		6200,
		[("Front bumper and bonnet", 3400, 3100), ("Headlamps", 1200, 1200), ("Labour", 1600, 1400)],
	)
	claims.act(c1, "start")
	claims.act(c1, "assess", notes=_("Garage estimate checked against parts prices"))
	c1.reload()
	if c1.status == "Pending Approval":
		claims.act(c1, "approve")
		c1.reload()
	payment = frappe.get_doc(
		{
			"doctype": "Insure Claim Payment",
			"claim": c1.name,
			"payee_type": "Repairer or Provider",
			"payee_name": "City Auto Works",
			"posting_date": ago(130),
			"payment_type": "Final",
			"amount": c1.approved_amount,
			"reference_no": "CHQ-55102",
		}
	)
	payment.insert(ignore_permissions=True)
	payment.submit()
	recovery = frappe.get_doc(
		{
			"doctype": "Insure Claim Recovery",
			"claim": c1.name,
			"recovery_type": "Salvage",
			"posting_date": ago(110),
			"amount": 350,
			"from_party": "Metro Salvage Yard",
		}
	)
	recovery.insert(ignore_permissions=True)
	recovery.submit()
	# a home claim rejected (wear and tear), and a health claim waiting for the adjuster
	c2 = claim(home1, "BLD", ago(40), "Roof leak", 2600, [("Roof repair", 2600, 0)])
	claims.act(c2, "start")
	claims.act(
		c2,
		"reject",
		reason=_("Gradual wear and tear of the roof is excluded under section 4.2 of the wording."),
	)
	c3 = claim(motor3, "THF", ago(5), "Car stolen from a parking lot", 17000, [])
	made["claims"] += [c1.name, c2.name, c3.name]

	# the agent's commission for the period
	agent = frappe.db.get_value("Insure Agent", {"agent_name": "Sara Malik"}, "name")
	statement = frappe.get_doc(
		{"doctype": "Insure Commission Statement", "agent": agent, "from_date": ago(365), "to_date": today}
	)
	statement.insert(ignore_permissions=True)
	if statement.lines:
		statement.submit()
	return made


def claim(policy, coverage, loss_date, cause, amount, items):
	doc = frappe.get_doc(
		{
			"doctype": "Insure Claim",
			"policy": policy.name,
			"coverage_code": coverage,
			"loss_date": loss_date,
			"reported_on": add_days(loss_date, 2),
			"cause": cause,
			"description": cause + ". " + _("Reported by phone; photos to follow."),
			"claimed_amount": amount,
			"channel": "Phone",
			"items": [{"description": d, "claimed": c, "assessed": a} for d, c, a in items],
		}
	)
	doc.insert(ignore_permissions=True)
	return doc
