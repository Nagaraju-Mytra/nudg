# Copyright (c) 2026, Nudg and contributors
# For license information, please see license.txt

from __future__ import annotations

from typing import Any

import frappe
from frappe import _


@frappe.whitelist()
def get_workspace_channels() -> dict[str, Any]:
	"""Return permitted channels (WhatsApp + Web Widget) and workspace capability flags."""
	if frappe.session.user == "Guest":
		frappe.throw(_("Log in to access Nudg."), frappe.PermissionError)

	channels: list[dict[str, Any]] = []
	has_whatsapp = False
	has_web_widget = False

	if frappe.db.exists("DocType", "WA Account"):
		from nudg.security import get_user_wa_accounts

		wa_names = get_user_wa_accounts(frappe.session.user)
		if wa_names:
			wa_fields = ["name", "account_name", "status"]
			if frappe.db.has_column("WA Account", "disabled"):
				wa_fields.append("disabled")
			wa_rows = frappe.get_list(
				"WA Account",
				filters={"name": ["in", wa_names]},
				fields=wa_fields,
				order_by="account_name asc",
			)
			for row in wa_rows:
				has_whatsapp = True
				channels.append({
					"id": row["name"],
					"label": row.get("account_name") or row["name"],
					"channel_type": "whatsapp",
					"icon": "lucide-message-circle",
					"status": "Inactive" if row.get("disabled") else (row.get("status") or "Active"),
					"unread_count": 0,
				})

	if frappe.db.exists("DocType", "Nudg Inbox"):
		inboxes = frappe.get_list(
			"Nudg Inbox",
			fields=["name", "inbox_name", "status", "widget_color"],
			order_by="inbox_name asc",
		)
		unread_rows = frappe.get_list(
			"Nudg Conversation",
			filters={"unread_count": [">", 0]},
			fields=["inbox", "unread_count"],
		)
		unread_by_inbox: dict[str, int] = {}
		for conv in unread_rows:
			ib = conv.get("inbox")
			if ib:
				unread_by_inbox[ib] = unread_by_inbox.get(ib, 0) + int(conv.get("unread_count") or 0)

		for row in inboxes:
			has_web_widget = True
			channels.append({
				"id": row["name"],
				"label": row.get("inbox_name") or row["name"],
				"channel_type": "web_widget",
				"icon": "lucide-globe",
				"color": row.get("widget_color") or "#16a34a",
				"status": row.get("status") or "Active",
				"unread_count": unread_by_inbox.get(row["name"], 0),
			})

	has_external_site = False
	if frappe.db.exists("DocType", "Nudg External Site"):
		sites = frappe.get_list("Nudg External Site", fields=["name", "site_name", "status"], limit_page_length=20)
		has_external_site = bool(sites)

	return {
		"channels": channels,
		"channels_count": len(channels) + (1 if has_external_site else 0),
		"capabilities": {
			"whatsapp": has_whatsapp,
			"web_widget": has_web_widget,
			"external_site": has_external_site,
			"templates": has_whatsapp,
			"catalogs": has_whatsapp,
			"campaigns": has_whatsapp,
		},
	}
