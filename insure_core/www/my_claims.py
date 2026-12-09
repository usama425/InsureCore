import frappe
from frappe import _

from insure_core.portal import my_claims

no_cache = 1


def get_context(context):
	context.no_cache = 1
	if frappe.session.user == "Guest":
		frappe.local.flags.redirect_location = "/login?redirect-to=/my-claims"
		raise frappe.Redirect
	try:
		context.update(my_claims())
	except frappe.PermissionError:
		frappe.clear_messages()
		context.claims = []
	context.title = _("My Claims")
	context.show_sidebar = True
