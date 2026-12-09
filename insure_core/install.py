"""Install InsureCore: roles, settings, the standard lines of business and instalment plans."""

import frappe
from frappe import _

from insure_core.utils.roles import ROLES
from insure_core.utils.settings import SETTINGS, clear_cache

# (line, code, risk type, description)
LINES = [
	("Motor", "MOT", "Vehicle", "Private cars, motorcycles and commercial vehicles."),
	("Property", "PROP", "Property", "Homes, shops and offices: buildings and contents."),
	("Health", "HLT", "Person", "Hospital and outpatient cover for people and families."),
	("Travel", "TRV", "Travel", "Medical and trip cover for journeys."),
	("Marine Cargo", "MAR", "Marine", "Goods in transit by sea, air and road."),
	("Liability", "LIA", "Liability", "Public, product and professional liability."),
]
# (plan, instalments, frequency, loading %, first instalment %)
PLANS = [
	("Single Payment", 1, "Monthly", 0, 0),
	("Half-Yearly", 2, "Half-Yearly", 2, 0),
	("Quarterly", 4, "Quarterly", 3, 0),
	("Monthly (10 Instalments)", 10, "Monthly", 5, 20),
]


def after_install():
	create_roles()
	create_masters()
	setup_settings()
	frappe.db.commit()
	print(_("InsureCore installed. Open the InsureCore workspace to get started."))


def before_tests():
	frappe.clear_cache()
	after_install()


def create_roles():
	for role, desk_access in ROLES:
		if not frappe.db.exists("Role", role):
			frappe.get_doc({"doctype": "Role", "role_name": role, "desk_access": desk_access}).insert(
				ignore_permissions=True
			)


def _insert(doctype: str, name: str, values: dict):
	if not frappe.db.exists(doctype, name):
		frappe.get_doc({"doctype": doctype, **values}).insert(ignore_permissions=True)


def create_masters():
	for line, code, risk_type, description in LINES:
		_insert(
			"Insure Line",
			line,
			{"line_name": line, "line_code": code, "risk_type": risk_type, "description": description},
		)
	for plan, count, frequency, loading, deposit in PLANS:
		_insert(
			"Insure Instalment Plan",
			plan,
			{
				"plan_name": plan,
				"instalments": count,
				"frequency": frequency,
				"loading_percent": loading,
				"deposit_percent": deposit,
			},
		)


def setup_settings():
	settings = frappe.get_doc(SETTINGS)
	if not settings.currency:
		settings.currency = frappe.db.get_default("currency") or "USD"
	if not settings.insurer_name:
		settings.insurer_name = "InsureCore Assurance"
	settings.flags.ignore_permissions = True
	settings.flags.ignore_mandatory = True
	settings.save()
	clear_cache()
