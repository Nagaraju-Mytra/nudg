# Copyright (c) 2026, Nudg and contributors
# For license information, please see license.txt

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
from typing import Any

import frappe
from frappe import _
from frappe.rate_limiter import rate_limit
from frappe.utils import get_datetime, now_datetime


def _request_origin() -> str | None:
	req = getattr(frappe.local, "request", None)
	if not req:
		return None
	headers = getattr(req, "headers", None) or {}
	return headers.get("Origin") or headers.get("Referer")


def _get_active_widget_inbox(website_token: str):
	token = (website_token or "").strip()
	if not token:
		frappe.throw(_("Missing website token."), frappe.PermissionError)

	from nudg.security import cache_get, cache_set

	cache_key = f"nudg:widget:token:{token}"
	name = cache_get(cache_key)
	if not name:
		name = frappe.db.get_value(
			"Nudg Inbox",
			{"website_token": token, "status": "Active"},
			"name",
		)
		if name:
			cache_set(cache_key, name, 120)
	if not name:
		frappe.throw(_("Invalid or inactive widget token."), frappe.PermissionError)
	inbox = frappe.get_cached_doc("Nudg Inbox", name)
	if getattr(inbox, "status", None) != "Active":
		frappe.throw(_("Invalid or inactive widget token."), frappe.PermissionError)
	origin = _request_origin()
	if origin and not inbox.allows_origin(origin):
		frappe.throw(_("Origin is not allowed for this widget."), frappe.PermissionError)
	return inbox


def _signing_key(inbox) -> bytes:
	secret = ""
	try:
		secret = inbox.get_password("hmac_secret") or ""
	except Exception:
		secret = ""
	if not secret:
		secret = str(getattr(frappe.local.conf, "secret_key", None) or frappe.local.site or "nudg-widget")
	return secret.encode("utf-8")


def _sign_session(inbox, source_id: str) -> str:
	payload = json.dumps({"i": inbox.name, "s": source_id}, separators=(",", ":"), sort_keys=True)
	b64 = base64.urlsafe_b64encode(payload.encode("utf-8")).decode("ascii")
	sig = hmac.new(_signing_key(inbox), b64.encode("ascii"), hashlib.sha256).hexdigest()
	return f"{b64}.{sig}"


def _verify_session(inbox, session_token: str | None) -> str | None:
	if not session_token or "." not in session_token:
		return None
	b64, sig = session_token.split(".", 1)
	expected = hmac.new(_signing_key(inbox), b64.encode("ascii"), hashlib.sha256).hexdigest()
	if not hmac.compare_digest(sig, expected):
		return None
	try:
		data = json.loads(base64.urlsafe_b64decode(b64.encode("ascii")).decode("utf-8"))
	except Exception:
		return None
	if data.get("i") != inbox.name or not data.get("s"):
		return None
	return str(data["s"])


def _sanitize_message(row: dict[str, Any]) -> dict[str, Any]:
	direction = row.get("direction")
	sent_or_received = row.get("sent_or_received") or ("Received" if direction == "Incoming" else "Sent")
	return {
		"name": row.get("name"),
		"content": row.get("body") if "body" in row else (row.get("content") or ""),
		"sent_or_received": sent_or_received,
		"sender_full_name": row.get("sender_name") or row.get("sender_full_name") or "",
		"content_type": row.get("content_type") or row.get("nudg_content_type") or "text",
		"creation": str(row.get("creation") or ""),
	}


def _find_or_create_contact(
	source_id: str,
	name: str | None = None,
	email: str | None = None,
	phone: str | None = None,
	identifier: str | None = None,
) -> str:
	email = (email or "").strip() or None
	phone = (phone or "").strip() or None
	identifier = (identifier or "").strip() or None
	clean_name = (name or "").strip() or None

	existing = None
	if identifier:
		existing = frappe.db.get_value("Contact", {"nudg_identifier": identifier}, "name")
	if not existing and email:
		existing = frappe.db.get_value("Contact", {"email_id": email}, "name")
	if not existing and phone:
		existing = frappe.db.get_value("Contact", {"mobile_no": phone}, "name")

	if existing:
		contact = frappe.get_doc("Contact", existing)
		changed = False
		if clean_name and (not contact.first_name or contact.first_name.startswith("Visitor ")):
			contact.first_name = clean_name
			changed = True
		if identifier and not contact.get("nudg_identifier"):
			contact.nudg_identifier = identifier
			changed = True
		if email and not any(r.email_id == email for r in (contact.email_ids or [])):
			contact.append("email_ids", {"email_id": email, "is_primary": 0 if contact.email_id else 1})
			changed = True
		if phone and not any(r.phone == phone for r in (contact.phone_nos or [])):
			contact.append("phone_nos", {"phone": phone, "is_primary_mobile_no": 0 if contact.mobile_no else 1})
			changed = True
		if changed:
			contact.save(ignore_permissions=True)
		return contact.name

	first_name = clean_name or email or phone or f"Visitor {source_id[:6]}"
	contact = frappe.new_doc("Contact")
	contact.first_name = first_name
	if identifier:
		contact.nudg_identifier = identifier
	if email:
		contact.append("email_ids", {"email_id": email, "is_primary": 1})
	if phone:
		contact.append("phone_nos", {"phone": phone, "is_primary_mobile_no": 1})
	contact.insert(ignore_permissions=True)
	return contact.name


def _active_conversation(inbox_name: str, source_id: str):
	name = frappe.db.get_value(
		"Nudg Conversation",
		{"inbox": inbox_name, "source_id": source_id},
		"name",
		order_by="modified desc",
	)
	return frappe.get_doc("Nudg Conversation", name) if name else None


def _publish_widget_message(conv, msg_dict: dict[str, Any]) -> None:
	try:
		frappe.publish_realtime(
			f"nudg_widget:{conv.pubsub_token}",
			_sanitize_message(msg_dict),
		)
	except Exception:
		pass


def _publish_inbox_update(inbox, conv, msg_dict: dict[str, Any]) -> None:
	recipients = [row.user for row in (inbox.members or []) if row.user]
	if inbox.owner and inbox.owner not in recipients:
		recipients.append(inbox.owner)
	payload = {
		"channel": "web_widget",
		"conversation": conv.name,
		"inbox": inbox.name,
		"status": conv.status,
		"message": _sanitize_message(msg_dict),
	}
	for user in recipients:
		try:
			frappe.publish_realtime("nudg_inbox", payload, user=user)
		except Exception:
			pass


@frappe.whitelist(allow_guest=True)
@rate_limit(limit=60, seconds=60)
def init_widget(website_token: str) -> dict[str, Any]:
	inbox = _get_active_widget_inbox(website_token)
	return inbox.to_public_config()


@frappe.whitelist(allow_guest=True)
@rate_limit(limit=30, seconds=60)
def create_or_resume_session(website_token: str, session_token: str | None = None) -> dict[str, Any]:
	inbox = _get_active_widget_inbox(website_token)
	source_id = _verify_session(inbox, session_token)
	if not source_id:
		source_id = f"vis_{secrets.token_urlsafe(16)}"
		session_token = _sign_session(inbox, source_id)
	conv = _active_conversation(inbox.name, source_id)
	return {
		"session_token": session_token,
		"pubsub_token": conv.pubsub_token if conv else None,
		"status": conv.status if conv else None,
	}


@frappe.whitelist(allow_guest=True)
@rate_limit(limit=20, seconds=60)
def set_user(
	website_token: str,
	session_token: str,
	identifier: str,
	identifier_hash: str | None = None,
	name: str | None = None,
	email: str | None = None,
	phone: str | None = None,
) -> dict[str, Any]:
	inbox = _get_active_widget_inbox(website_token)
	source_id = _verify_session(inbox, session_token)
	if not source_id:
		frappe.throw(_("Invalid widget session."), frappe.PermissionError)

	verified = False
	if identifier_hash:
		expected = hmac.new(
			_signing_key(inbox),
			str(identifier).encode("utf-8"),
			hashlib.sha256,
		).hexdigest()
		if not hmac.compare_digest(str(identifier_hash), expected):
			frappe.throw(_("Invalid HMAC identity signature."), frappe.PermissionError)
		verified = True

	contact_name = _find_or_create_contact(
		source_id=source_id,
		name=name,
		email=email,
		phone=phone,
		identifier=identifier,
	)
	new_token = _sign_session(inbox, identifier)
	conv = _active_conversation(inbox.name, identifier)
	if conv and verified and not conv.hmac_verified:
		conv.db_set("hmac_verified", 1)
	return {
		"session_token": new_token,
		"contact": contact_name,
		"hmac_verified": verified,
		"pubsub_token": conv.pubsub_token if conv else None,
	}


@frappe.whitelist(allow_guest=True)
@rate_limit(limit=300, seconds=60)
def get_messages(
	website_token: str,
	session_token: str,
	limit: int = 50,
	after: str | None = None,
) -> dict[str, Any]:
	inbox = _get_active_widget_inbox(website_token)
	source_id = _verify_session(inbox, session_token)
	if not source_id:
		frappe.throw(_("Invalid widget session."), frappe.PermissionError)

	conv = _active_conversation(inbox.name, source_id)
	if not conv:
		identified = not source_id.startswith("vis_")
		return {"messages": [], "status": None, "pubsub_token": None, "identified": identified}

	filters: dict[str, Any] = {"conversation": conv.name, "is_private": 0}
	if after:
		filters["creation"] = [">", after]

	rows = frappe.get_all(
		"Nudg Message",
		filters=filters,
		fields=["name", "body", "direction", "sender_name", "content_type", "creation"],
		order_by="creation asc",
		limit_page_length=min(int(limit or 50), 200),
	)
	contact_email = frappe.db.get_value("Contact", conv.contact, "email_id")
	return {
		"messages": [_sanitize_message(r) for r in rows],
		"status": conv.status,
		"pubsub_token": conv.pubsub_token,
		"csat_rating": conv.csat_rating,
		"identified": bool(conv.hmac_verified or contact_email or not source_id.startswith("vis_")),
	}


@frappe.whitelist(allow_guest=True)
@rate_limit(limit=30, seconds=60)
def send_message(
	website_token: str,
	session_token: str,
	body: str,
	pre_chat: str | dict | None = None,
) -> dict[str, Any]:
	inbox = _get_active_widget_inbox(website_token)
	source_id = _verify_session(inbox, session_token)
	if not source_id:
		frappe.throw(_("Invalid widget session."), frappe.PermissionError)

	text = (body or "").strip()
	if not text:
		frappe.throw(_("Message cannot be empty."), frappe.ValidationError)

	if isinstance(pre_chat, str):
		try:
			pre_chat = json.loads(pre_chat)
		except Exception:
			pre_chat = {}
	pre_chat = pre_chat if isinstance(pre_chat, dict) else {}

	conv = _active_conversation(inbox.name, source_id)
	now = now_datetime()
	is_new_conv = not conv
	if not conv:
		contact_name = _find_or_create_contact(
			source_id=source_id,
			name=pre_chat.get("name"),
			email=pre_chat.get("email"),
			phone=pre_chat.get("phone"),
		)
		conv = frappe.get_doc({
			"doctype": "Nudg Conversation",
			"inbox": inbox.name,
			"contact": contact_name,
			"source_id": source_id,
			"status": "Open",
			"last_incoming_at": now,
			"last_message_at": now,
			"unread_count": 1,
		})
		conv.insert(ignore_permissions=True)

	sender_name = frappe.db.get_value("Contact", conv.contact, "first_name") or "Visitor"
	msg_doc = frappe.get_doc({
		"doctype": "Nudg Message",
		"conversation": conv.name,
		"inbox": inbox.name,
		"direction": "Incoming",
		"content_type": "text",
		"sender_type": "Contact",
		"sender_name": sender_name,
		"delivery_status": "Sent",
		"is_private": 0,
		"body": text,
	})
	msg_doc.insert(ignore_permissions=True)

	conv_updates: dict[str, Any] = {
		"last_message_details": json.dumps({"body": text[:120], "direction": "Incoming", "sender": sender_name}),
	}
	if not is_new_conv:
		conv_updates["last_incoming_at"] = now
		conv_updates["last_message_at"] = now
		conv_updates["unread_count"] = int(conv.unread_count or 0) + 1
		if conv.status in ("Resolved", "Snoozed"):
			conv_updates["status"] = "Open"
			conv.status = "Open"
	frappe.db.set_value("Nudg Conversation", conv.name, conv_updates, update_modified=False)

	msg_dict = _sanitize_message(msg_doc.as_dict())
	_publish_inbox_update(inbox, conv, msg_dict)
	_publish_widget_message(conv, msg_dict)

	if inbox.enable_ai_bot and inbox.ai_chatbot:
		frappe.enqueue(
			"nudg.widget_api.run_bot_reply",
			queue="short",
			inbox_name=inbox.name,
			conversation_name=conv.name,
			message_text=text,
		)

	return {"message": msg_dict, "pubsub_token": conv.pubsub_token, "status": conv.status}


@frappe.whitelist(allow_guest=True)
@rate_limit(limit=10, seconds=60)
def submit_csat(
	website_token: str,
	session_token: str,
	rating: int,
	feedback: str | None = None,
) -> dict[str, Any]:
	inbox = _get_active_widget_inbox(website_token)
	source_id = _verify_session(inbox, session_token)
	if not source_id:
		frappe.throw(_("Invalid widget session."), frappe.PermissionError)
	conv = _active_conversation(inbox.name, source_id)
	if not conv or conv.status != "Resolved":
		frappe.throw(_("CSAT is only available for resolved conversations."), frappe.ValidationError)
	score = int(rating)
	if score < 1 or score > 5:
		frappe.throw(_("Rating must be between 1 and 5."), frappe.ValidationError)
	conv.db_set({"csat_rating": score, "csat_feedback": (feedback or "").strip()[:1000]})
	return {"ok": True, "csat_rating": score}


@frappe.whitelist(allow_guest=True)
def get_site_auto_embed_token() -> dict[str, str | None]:
	token = frappe.db.get_value(
		"Nudg Inbox",
		{"status": "Active", "auto_embed_on_site": 1},
		"website_token",
	)
	return {"website_token": token}


def run_bot_reply(inbox_name: str, conversation_name: str, message_text: str) -> None:
	if not frappe.db.exists("Nudg Inbox", inbox_name) or not frappe.db.exists("Nudg Conversation", conversation_name):
		return
	inbox = frappe.get_doc("Nudg Inbox", inbox_name)
	conv = frappe.get_doc("Nudg Conversation", conversation_name)
	if not inbox.enable_ai_bot or not inbox.ai_chatbot:
		return
	try:
		from nudg.chatbot.ai_responder import AIResponder

		settings = frappe.get_doc("WA Chatbot", inbox.ai_chatbot)
		if not settings.enabled:
			return
		reply = AIResponder(settings).generate_response(message_text)
		if not reply:
			return
		msg_doc = frappe.get_doc({
			"doctype": "Nudg Message",
			"conversation": conv.name,
			"inbox": inbox.name,
			"direction": "Outgoing",
			"content_type": "text",
			"sender_type": "Bot",
			"sender_name": inbox.welcome_title or inbox.inbox_name,
			"delivery_status": "Sent",
			"is_private": 0,
			"body": reply,
		})
		msg_doc.insert(ignore_permissions=True)
		conv.db_set({
			"last_message_at": now_datetime(),
			"last_message_details": json.dumps({
				"body": reply[:120],
				"direction": "Outgoing",
				"sender": inbox.welcome_title or inbox.inbox_name,
			}),
		})
		msg_dict = _sanitize_message(msg_doc.as_dict())
		_publish_widget_message(conv, msg_dict)
		_publish_inbox_update(inbox, conv, msg_dict)
	except Exception:
		frappe.log_error(title="Nudg widget bot reply failed")


# -----------------------------------------------------------------------------
# Desk Agent APIs (Permission-Checked via frappe.get_list)
# -----------------------------------------------------------------------------


def _require_login() -> None:
	if frappe.session.user == "Guest":
		frappe.throw(_("Log in to access Nudg."), frappe.PermissionError)


@frappe.whitelist()
def list_widget_inboxes() -> list[dict[str, Any]]:
	_require_login()
	if not frappe.db.exists("DocType", "Nudg Inbox"):
		return []
	return frappe.get_list(
		"Nudg Inbox",
		fields=[
			"name",
			"inbox_name",
			"status",
			"website_token",
			"widget_color",
			"welcome_title",
			"welcome_tagline",
			"allowed_domains",
			"pre_chat_enabled",
			"enable_ai_bot",
			"ai_chatbot",
			"whatsapp_fallback_account",
			"external_site",
			"auto_embed_on_site",
			"modified",
		],
		order_by="modified desc",
	)


@frappe.whitelist()
def save_widget_inbox(
	inbox_name: str,
	name: str | None = None,
	widget_color: str = "#16a34a",
	welcome_title: str | None = None,
	welcome_tagline: str | None = None,
	allowed_domains: str | None = None,
	pre_chat_enabled: int = 1,
	enable_ai_bot: int = 0,
	ai_chatbot: str | None = None,
	whatsapp_fallback_account: str | None = None,
	external_site: str | None = None,
	auto_embed_on_site: int = 0,
	status: str = "Active",
) -> dict[str, Any]:
	_require_login()
	if name:
		doc = frappe.get_doc("Nudg Inbox", name)
		doc.check_permission("write")
	else:
		doc = frappe.new_doc("Nudg Inbox")
	doc.inbox_name = inbox_name
	doc.widget_color = widget_color
	doc.welcome_title = welcome_title or inbox_name
	doc.welcome_tagline = welcome_tagline
	doc.allowed_domains = allowed_domains
	doc.pre_chat_enabled = int(bool(pre_chat_enabled))
	doc.enable_ai_bot = int(bool(enable_ai_bot))
	doc.ai_chatbot = ai_chatbot or None
	doc.whatsapp_fallback_account = whatsapp_fallback_account or None
	doc.external_site = external_site or None
	doc.auto_embed_on_site = int(bool(auto_embed_on_site))
	doc.status = status
	doc.save()
	return {"name": doc.name, "website_token": doc.website_token, "inbox_name": doc.inbox_name}


@frappe.whitelist()
def get_widget_hmac_secret(inbox: str) -> dict[str, str]:
	_require_login()
	doc = frappe.get_doc("Nudg Inbox", inbox)
	doc.check_permission("write")
	return {"hmac_secret": doc.get_password("hmac_secret") or ""}


@frappe.whitelist()
def list_widget_conversations(status: str | None = None, inbox: str | None = None) -> list[dict[str, Any]]:
	_require_login()
	if not frappe.db.exists("DocType", "Nudg Conversation"):
		return []
	filters: dict[str, Any] = {}
	if status and status != "all":
		filters["status"] = status
	if inbox:
		filters["inbox"] = inbox
	rows = frappe.get_list(
		"Nudg Conversation",
		filters=filters,
		fields=[
			"name",
			"inbox",
			"contact",
			"status",
			"last_message_at",
			"last_message_details",
			"unread_count",
			"csat_rating",
		],
		order_by="last_message_at desc",
		limit_page_length=50,
	)
	for row in rows:
		c = frappe.db.get_value(
			"Contact",
			row["contact"],
			["full_name", "first_name", "email_id", "mobile_no"],
			as_dict=True,
		) or {}
		row["contact_name"] = c.get("full_name") or c.get("first_name") or c.get("email_id") or c.get("mobile_no") or row["contact"]
		row["contact_email"] = c.get("email_id")
		row["contact_phone"] = c.get("mobile_no")
		row["inbox_name"] = frappe.db.get_value("Nudg Inbox", row["inbox"], "inbox_name")
		details = row.get("last_message_details")
		if isinstance(details, str):
			try:
				details = json.loads(details)
			except Exception:
				details = {}
		if isinstance(details, dict) and details.get("body"):
			row["last_message_preview"] = str(details.get("body") or "")[:120]
			row["last_message_direction"] = details.get("direction") or "Incoming"
		else:
			last_msg = frappe.db.get_value(
				"Nudg Message",
				{"conversation": row["name"], "is_private": 0},
				["body", "direction"],
				order_by="creation desc",
				as_dict=True,
			) or {}
			row["last_message_preview"] = (last_msg.get("body") or "")[:120]
			row["last_message_direction"] = last_msg.get("direction") or "Incoming"
	return rows


@frappe.whitelist()
def get_widget_thread(conversation: str) -> dict[str, Any]:
	_require_login()
	conv = frappe.get_doc("Nudg Conversation", conversation)
	conv.check_permission("read")
	if conv.unread_count:
		conv.db_set("unread_count", 0)
		if not getattr(getattr(frappe.local, "flags", None), "in_test", False):
			frappe.db.commit()
		frappe.publish_realtime(
			"nudg_inbox",
			{"channel": "web_widget", "conversation": conv.name, "unread_count": 0},
			after_commit=True,
		)
	messages = frappe.get_list(
		"Nudg Message",
		filters={"conversation": conv.name},
		fields=["name", "body", "direction", "sender_name", "content_type", "is_private", "creation"],
		order_by="creation asc",
		limit_page_length=200,
	)
	notes = frappe.get_all(
		"Comment",
		filters={"reference_doctype": "Nudg Conversation", "reference_name": conv.name, "comment_type": "Comment"},
		fields=["name", "content", "comment_by", "creation"],
		order_by="creation asc",
	)
	contact = frappe.db.get_value(
		"Contact",
		conv.contact,
		["first_name", "email_id", "mobile_no", "nudg_identifier"],
		as_dict=True,
	) or {}
	return {
		"conversation": {
			"name": conv.name,
			"inbox": conv.inbox,
			"status": conv.status,
			"csat_rating": conv.csat_rating,
			"csat_feedback": conv.csat_feedback,
			"linked_doctype": conv.linked_doctype,
			"linked_document": conv.linked_document,
		},
		"contact": contact,
		"messages": [_sanitize_message(m) for m in messages],
		"notes": notes,
	}


@frappe.whitelist()
def send_widget_reply(conversation: str, body: str) -> dict[str, Any]:
	_require_login()
	conv = frappe.get_doc("Nudg Conversation", conversation)
	conv.check_permission("write")
	text = (body or "").strip()
	if not text:
		frappe.throw(_("Reply cannot be empty."), frappe.ValidationError)
	inbox = frappe.get_doc("Nudg Inbox", conv.inbox)
	sender_name = frappe.utils.get_fullname(frappe.session.user) or frappe.session.user
	msg_doc = frappe.get_doc({
		"doctype": "Nudg Message",
		"conversation": conv.name,
		"inbox": inbox.name,
		"direction": "Outgoing",
		"content_type": "text",
		"sender_type": "User",
		"sender_name": sender_name,
		"delivery_status": "Sent",
		"is_private": 0,
		"body": text,
	})
	msg_doc.insert(ignore_permissions=True)
	conv.db_set({
		"last_message_at": get_datetime(msg_doc.creation),
		"last_message_details": json.dumps({"body": text[:120], "direction": "Outgoing", "sender": sender_name}),
		"unread_count": 0,
	})

	msg_dict = _sanitize_message(msg_doc.as_dict())
	_publish_widget_message(conv, msg_dict)
	_publish_inbox_update(inbox, conv, msg_dict)
	return {"message": msg_dict}


@frappe.whitelist()
def update_widget_conversation_status(conversation: str, status: str) -> dict[str, Any]:
	_require_login()
	if status not in ("Open", "Pending", "Snoozed", "Resolved"):
		frappe.throw(_("Invalid status."), frappe.ValidationError)
	conv = frappe.get_doc("Nudg Conversation", conversation)
	conv.check_permission("write")
	conv.db_set("status", status)
	try:
		frappe.publish_realtime(
			f"nudg_widget:{conv.pubsub_token}",
			{"event": "status_changed", "status": status},
		)
	except Exception:
		pass
	return {"name": conv.name, "status": status}


def _resolve_external_site_for_inbox(inbox_doc) -> str | None:
	if getattr(inbox_doc, "external_site", None):
		return inbox_doc.external_site
	if frappe.db.exists("DocType", "Nudg External Site Channel"):
		return frappe.db.get_value(
			"Nudg External Site Channel",
			{"channel_doctype": "Nudg Inbox", "channel_name": inbox_doc.name, "parenttype": "Nudg External Site"},
			"parent",
		)
	return None


@frappe.whitelist()
def create_linked_record(
	conversation: str,
	target_doctype: str,
	subject: str | None = None,
) -> dict[str, Any]:
	_require_login()
	if target_doctype not in ("Lead", "Issue"):
		frappe.throw(_("Only Lead or Issue can be created from a conversation."), frappe.ValidationError)

	conv = frappe.get_doc("Nudg Conversation", conversation)
	conv.check_permission("write")
	inbox = frappe.get_doc("Nudg Inbox", conv.inbox)
	contact = frappe.get_doc("Contact", conv.contact)
	last_msg = frappe.db.get_value(
		"Nudg Message",
		{"conversation": conv.name, "is_private": 0},
		"body",
		order_by="creation desc",
	) or ""
	title = (subject or "").strip() or (last_msg[:80] if last_msg else f"Website Chat ({contact.first_name})")

	if target_doctype == "Lead":
		payload = {
			"doctype": "Lead",
			"first_name": contact.first_name or "Website Visitor",
			"lead_name": contact.first_name or contact.email_id or "Website Visitor",
			"email_id": contact.email_id,
			"mobile_no": contact.mobile_no,
			"source": "Website",
		}
	else:
		payload = {
			"doctype": "Issue",
			"subject": title,
			"raised_by": contact.email_id,
			"description": last_msg or title,
		}

	ext_site_name = _resolve_external_site_for_inbox(inbox)
	doc_name = None
	if ext_site_name and frappe.db.exists("Nudg External Site", ext_site_name):
		site = frappe.get_doc("Nudg External Site", ext_site_name)
		api_secret = site.get_password("api_secret") if site.api_secret else ""
		if site.site_url and site.api_key and api_secret:
			from nudg.integrations.erpnext.client import ERPNextClient

			client = ERPNextClient(site.site_url, site.api_key, api_secret)
			created = client.post(f"/api/resource/{target_doctype}", payload)
			doc_name = (created or {}).get("data", {}).get("name") or (created or {}).get("name")

	if not doc_name:
		if not frappe.db.exists("DocType", target_doctype):
			frappe.throw(
				_("{0} DocType is not installed locally and no connected External Site is linked to this inbox.").format(
					target_doctype
				),
				frappe.ValidationError,
			)
		local_doc = frappe.get_doc(payload)
		local_doc.insert()
		doc_name = local_doc.name

	conv.db_set({"linked_doctype": target_doctype, "linked_document": doc_name})
	return {"linked_doctype": target_doctype, "linked_document": doc_name}


@frappe.whitelist()
def list_external_sites() -> list[dict[str, Any]]:
	_require_login()
	if not frappe.db.exists("DocType", "Nudg External Site"):
		return []
	sites = frappe.get_list(
		"Nudg External Site",
		fields=["name", "site_name", "site_url", "status", "api_key", "last_error", "modified"],
		order_by="modified desc",
	)
	for row in sites:
		row["channels"] = frappe.get_all(
			"Nudg External Site Channel",
			filters={"parent": row["name"], "parenttype": "Nudg External Site"},
			fields=["channel_doctype", "channel_name"],
			order_by="idx asc",
		)
	return sites


@frappe.whitelist()
def save_external_site(
	site_name: str,
	site_url: str,
	status: str = "Pending",
	api_key: str | None = None,
	api_secret: str | None = None,
	channels: str | list | None = None,
	name: str | None = None,
) -> dict[str, Any]:
	_require_login()
	if name and frappe.db.exists("Nudg External Site", name):
		doc = frappe.get_doc("Nudg External Site", name)
		doc.check_permission("write")
	else:
		doc = frappe.new_doc("Nudg External Site")
		doc.site_name = site_name

	doc.site_url = site_url
	doc.status = status
	if api_key is not None:
		doc.api_key = api_key
	if api_secret:
		doc.api_secret = api_secret

	if isinstance(channels, str):
		try:
			channels = json.loads(channels)
		except Exception:
			channels = []
	if isinstance(channels, list):
		doc.set("channels", [])
		for ch in channels:
			if isinstance(ch, dict) and ch.get("channel_doctype") and ch.get("channel_name"):
				doc.append(
					"channels",
					{"channel_doctype": ch["channel_doctype"], "channel_name": ch["channel_name"]},
				)

	doc.save()
	return {"name": doc.name, "site_name": doc.site_name, "status": doc.status}


@frappe.whitelist()
def delete_external_site(name: str) -> dict[str, bool]:
	_require_login()
	doc = frappe.get_doc("Nudg External Site", name)
	doc.check_permission("delete")
	doc.delete()
	return {"ok": True}
