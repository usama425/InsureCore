import frappe
from frappe import _

from insure_core.portal import claimable_policies

no_cache = 1


def get_context(context):
	context.no_cache = 1
	if frappe.session.user == "Guest":
		frappe.local.flags.redirect_location = "/login?redirect-to=/file-claim"
		raise frappe.Redirect
	try:
		context.policies = claimable_policies()
	except frappe.PermissionError:
		frappe.clear_messages()
		context.policies = []
	context.selected = frappe.form_dict.get("policy") or ""
	context.document_types = [
		o
		for o in frappe.get_meta("Insure Claim Document").get_field("document_type").options.split("\n")
		if o
	]
	context.title = _("Report a Claim")
	context.parents = [{"route": "/my-claims", "title": _("My Claims")}]
