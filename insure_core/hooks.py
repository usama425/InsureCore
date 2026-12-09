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
