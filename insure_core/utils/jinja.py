"""Helpers for InsureCore's print formats and emails."""

import base64
import io

import frappe
from frappe.utils import flt, get_url, money_in_words

from insure_core.utils.settings import currency, get_settings, insurer_name


def insure_company() -> dict:
	s = get_settings()
	return {
		"name": insurer_name(),
		"logo": s.logo,
		"licence": s.license_no,
		"address": s.address,
		"phone": s.support_phone,
		"email": s.claims_email,
		"currency": currency(),
	}


def insure_in_words(amount) -> str:
	return money_in_words(abs(flt(amount)), currency())


def insure_verify_url(policy) -> str:
	return get_url(f"/verify-policy?policy={policy.name}&code={policy.verification_code or ''}")


def insure_qr(text: str, scale: int = 3) -> str:
	"""A QR code as an SVG data URI (Frappe ships PyQRCode)."""
	try:
		import pyqrcode
	except ImportError:
		return ""
	stream = io.BytesIO()
	pyqrcode.create(text).svg(stream, scale=scale, xmldecl=False, omithw=False, svgclass=None, lineclass=None)
	return "data:image/svg+xml;base64," + base64.b64encode(stream.getvalue()).decode()


def insure_policy_claims(policy: str) -> list:
	return frappe.get_all(
		"Insure Claim",
		filters={"policy": policy, "status": ("!=", "Withdrawn")},
		fields=["name", "loss_date", "coverage_name", "status", "paid_amount"],
		order_by="loss_date asc",
	)
