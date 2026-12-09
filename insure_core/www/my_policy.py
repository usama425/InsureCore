import frappe
from frappe import _

from insure_core.portal import policy_detail

no_cache = 1


def get_context(context):
	context.no_cache = 1
	name = frappe.form_dict.get("name")
	if frappe.session.user == "Guest":
		frappe.local.flags.redirect_location = (
			f"/login?redirect-to=/my-policies/{frappe.utils.quote(name or '')}"
		)
		raise frappe.Redirect
	try:
		context.update(policy_detail(name))
	except (frappe.DoesNotExistError, frappe.PermissionError):
		frappe.clear_messages()
		context.policy = None
	context.title = _("Policy {0}").format(name) if context.policy else _("Policy")
	context.parents = [{"route": "/my-policies", "title": _("My Policies")}]
