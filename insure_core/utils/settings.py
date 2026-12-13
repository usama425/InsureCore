"""InsureCore Settings, cached for the request, and a few site-wide helpers."""

import frappe
from frappe import _
from frappe.utils import cint, flt, get_url

SETTINGS = "InsureCore Settings"

# Where the desk lives: /desk from Frappe v16, /app before
DESK = "/desk"


def get_settings():
	return frappe.get_cached_doc(SETTINGS)


def setting(fieldname: str, default=None):
	value = get_settings().get(fieldname)
	return default if value in (None, "") else value


def setting_int(fieldname: str, default: int = 0) -> int:
	value = get_settings().get(fieldname)
	return default if value in (None, "") else cint(value)


def setting_float(fieldname: str, default: float = 0.0) -> float:
	value = get_settings().get(fieldname)
	return default if value in (None, "") else flt(value)


def desk_url(path: str = "", full: bool = False) -> str:
	"""A link into the desk, e.g. desk_url("insure-claim") → /desk/insure-claim."""
	url = DESK + ("/" + path.lstrip("/") if path else "")
	return get_url(url) if full else url


def settings_link() -> str:
	url = desk_url("insurecore-settings")
	label = _("InsureCore Settings")
	return f'<a href="{url}">{label}</a>'


def erpnext_installed() -> bool:
	return "erpnext" in frappe.get_installed_apps()


def insurer_name() -> str:
	return setting("insurer_name") or "InsureCore"


def currency() -> str:
	return setting("currency") or frappe.db.get_default("currency") or "USD"


def _cache() -> dict:
	if not hasattr(frappe.local, "insure_core_cache"):
		frappe.local.insure_core_cache = {}
	return frappe.local.insure_core_cache


def request_cache(key: str) -> dict:
	"""A dict that lives for the current request (or test), for lookups done many times."""
	return _cache().setdefault(key, {})


def clear_cache():
	if hasattr(frappe.local, "insure_core_cache"):
		del frappe.local.insure_core_cache
