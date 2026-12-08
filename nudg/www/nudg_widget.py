import frappe

no_cache = 1
safe_render = False


def get_context(context):
	context.website_token = frappe.form_dict.get("token") or ""
