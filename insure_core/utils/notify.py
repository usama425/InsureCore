"""Who hears about what: realtime updates on the desk, and the emails sent from utils/emails.py."""

import frappe


def claim_status_changed(claim, before: str) -> None:
	"""Tell the desk (the claims board refreshes) that a claim moved."""
	frappe.publish_realtime(
		"insure_claim_update",
		{"name": claim.name, "status": claim.status, "before": before},
		doctype="Insure Claim",
		after_commit=True,
	)


def renewal_quoted(quote) -> None:
	"""Hook for the renewal notice; emails.py sends it when policy emails are on."""
