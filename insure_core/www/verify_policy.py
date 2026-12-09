import frappe
from frappe import _

from insure_core.portal import verify

no_cache = 1


def get_context(context):
	context.no_cache = 1
	policy, code = frappe.form_dict.get("policy"), frappe.form_dict.get("code")
	context.policy, context.code = policy or "", code or ""
	context.result = verify(policy, code) if policy and code else None
	context.title = _("Check a Certificate")
