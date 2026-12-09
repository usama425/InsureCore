"""InsureCore's roles and the checks every endpoint makes."""

import frappe
from frappe import _

MANAGER = "Insure Manager"
UNDERWRITER = "Insure Underwriter"
ADJUSTER = "Insure Claims Adjuster"
BILLING = "Insure Billing Officer"
AGENT = "Insure Agent"
POLICYHOLDER = "Insure Policyholder"
STAFF = (MANAGER, UNDERWRITER, ADJUSTER, BILLING)

# (role, desk access)
ROLES = [
	(MANAGER, 1),
	(UNDERWRITER, 1),
	(ADJUSTER, 1),
	(BILLING, 1),
	(AGENT, 1),
	(POLICYHOLDER, 0),
]


def roles(user: str | None = None) -> set[str]:
	return set(frappe.get_roles(user or frappe.session.user))


def has_any(*wanted, user: str | None = None) -> bool:
	mine = roles(user)
	return "System Manager" in mine or bool(mine & set(wanted))


def is_manager(user: str | None = None) -> bool:
	return has_any(MANAGER, user=user)


def is_staff(user: str | None = None) -> bool:
	return has_any(*STAFF, user=user)


def require(*wanted) -> None:
	if not has_any(*wanted):
		frappe.throw(
			_("You need one of these roles: {0}.").format(", ".join(_(r) for r in wanted)),
			frappe.PermissionError,
		)


def has_app_permission() -> bool:
	return has_any(*STAFF, AGENT)
