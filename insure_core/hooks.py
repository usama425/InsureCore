app_name = "insure_core"
app_title = "InsureCore"
app_publisher = "Usama Abdullah"
app_description = "Insurance core on Frappe: products and rating, quotes and underwriting, policies, endorsements and renewals, premium billing and commission, claims with reserves and recoveries, and a policyholder portal"
app_email = "uabdullah425@gmail.com"
app_license = "MIT"

add_to_apps_screen = [
	{
		"name": "insure_core",
		"logo": "/assets/insure_core/images/insurecore-logo.svg",
		"title": "InsureCore",
		"route": "/desk/insurecore",
		"has_permission": "insure_core.utils.roles.has_app_permission",
	}
]

# Assets
app_include_css = "/assets/insure_core/css/insure_core.css"
app_include_js = "/assets/insure_core/js/insure_core.js"
web_include_css = "/assets/insure_core/css/insure_core_web.css"

# Installation
after_install = "insure_core.install.after_install"
after_migrate = "insure_core.install.after_migrate"
before_uninstall = "insure_core.install.before_uninstall"
before_tests = "insure_core.install.before_tests"

# An agent sees their own book; a policyholder their own invoices, receipts and claims
permission_query_conditions = {
	"Insure Policyholder": "insure_core.utils.permissions.policyholder_query",
	"Insure Quote": "insure_core.utils.permissions.quote_query",
	"Insure Policy": "insure_core.utils.permissions.policy_query",
	"Insure Claim": "insure_core.utils.permissions.claim_query",
	"Insure Premium Invoice": "insure_core.utils.permissions.invoice_query",
	"Insure Premium Receipt": "insure_core.utils.permissions.receipt_query",
	"Insure Commission": "insure_core.utils.permissions.commission_query",
	"Insure Commission Statement": "insure_core.utils.permissions.statement_query",
	"Insure Endorsement": "insure_core.utils.permissions.endorsement_query",
	"Insure Referral": "insure_core.utils.permissions.referral_query",
}
has_permission = {
	doctype: "insure_core.utils.permissions.has_permission"
	for doctype in (
		"Insure Policyholder",
		"Insure Quote",
		"Insure Policy",
		"Insure Claim",
		"Insure Premium Invoice",
		"Insure Premium Receipt",
		"Insure Commission",
		"Insure Commission Statement",
		"Insure Endorsement",
		"Insure Referral",
	)
}

# Optional ERPNext accounting: draft Journal Entries, and an entry cancelled in accounts frees its source
_posting = {
	"on_submit": "insure_core.utils.accounting.on_submit",
	"before_cancel": "insure_core.utils.accounting.before_cancel",
}
doc_events = {
	"Insure Premium Invoice": _posting,
	"Insure Premium Receipt": _posting,
	"Insure Claim Payment": _posting,
	"Insure Claim Recovery": _posting,
	"Insure Commission Statement": _posting,
	"Journal Entry": {
		"on_cancel": "insure_core.utils.accounting.on_journal_entry_cancel",
		"on_trash": "insure_core.utils.accounting.on_journal_entry_trash",
	},
}

scheduler_events = {
	"cron": {
		# quotes, instalment invoices, policy status and renewal quotes, early in the morning
		"30 1 * * *": ["insure_core.tasks.daily"],
		"0 8 * * *": ["insure_core.tasks.reminders", "insure_core.tasks.send_daily_digest"],
	},
}

jinja = {
	"methods": [
		"insure_core.utils.jinja.insure_company",
		"insure_core.utils.jinja.insure_in_words",
		"insure_core.utils.jinja.insure_verify_url",
		"insure_core.utils.jinja.insure_qr",
		"insure_core.utils.jinja.insure_policy_claims",
	],
}

# The policyholder portal
portal_menu_items = [
	{"title": "My Policies", "route": "/my-policies", "role": "Insure Policyholder"},
	{"title": "My Claims", "route": "/my-claims", "role": "Insure Policyholder"},
	{"title": "Report a Claim", "route": "/file-claim", "role": "Insure Policyholder"},
	{"title": "Get a Quote", "route": "/get-quote"},
]

website_route_rules = [
	{"from_route": "/my-policies/<name>", "to_route": "my-policy"},
]
