import frappe
from frappe import _

from insure_core.portal import online_products
from insure_core.utils.parties import policyholder_for_user
from insure_core.utils.settings import currency, insurer_name

no_cache = 1


def get_context(context):
	context.no_cache = 1
	context.products = online_products()
	context.plans = frappe.get_all(
		"Insure Instalment Plan",
		filters={"is_active": 1},
		fields=["name", "instalments"],
		order_by="instalments asc",
	)
	context.logged_in = bool(policyholder_for_user())
	context.currency = currency()
	context.insurer = insurer_name()
	context.title = _("Get a Quote")
