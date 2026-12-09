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
