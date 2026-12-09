import frappe
from frappe import _

from insure_core.portal import my_policies

no_cache = 1


def get_context(context):
	context.no_cache = 1
	if frappe.session.user == "Guest":
		frappe.local.flags.redirect_location = "/login?redirect-to=/my-policies"
		raise frappe.Redirect
	try:
		context.update(my_policies())
	except frappe.PermissionError:
		frappe.clear_messages()
		context.policies, context.holder = [], None
	context.title = _("My Policies")
	context.show_sidebar = True
