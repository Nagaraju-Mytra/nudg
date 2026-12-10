# Copyright (c) 2026, Nudg and contributors
# For license information, please see license.txt

"""Whitelisted Inbound Webhook Receiver for Meta WhatsApp Cloud API.

Route: /api/method/nudg.integrations.webhook.handler
Alias: /api/method/nudg.integrations.webhook.receive

Supports:
- GET: Webhook challenge verification (hub.mode == "subscribe", hub.verify_token, hub.challenge)
- POST: Validates X-Hub-Signature-256 HMAC-SHA256 signature, deduplicates messages,
        resolves contact, emits realtime events, and applies STOP opt-outs.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging

from werkzeug.wrappers import Response

import frappe
from frappe import _

logger = logging.getLogger("nudg.integrations.webhook")


@frappe.whitelist(allow_guest=True, methods=["GET", "POST"])
def handler() -> Response | str:
	"""Entry point delegating to standard Frappe WhatsApp webhook handler.

	The raw payload is kept for this request so the chatbot can read button
	ids and WhatsApp Flow replies, which the official message row does not store.
	"""
	request = getattr(frappe.local, "request", None)
	method = getattr(request, "method", "GET") if request else "GET"
	if method == "GET":
		return _handle_verification()
	_verify_meta_signature()
	payload = _peek_payload()
	frappe.flags.nudg_webhook_payload = payload
	from nudg.integrations.coexistence import consume
	from nudg.integrations.site_store import ingest, payload_is_remote

	consume(payload)
	if payload_is_remote(payload):
		ingest(payload)
		frappe.response.http_status_code = 200
		return "ok"

	from nudg.integrations.whatsapp.adapter import handle_webhook

	return handle_webhook()


@frappe.whitelist(allow_guest=True, methods=["GET", "POST"])
def receive() -> Response | str:
	"""Alias delegating to standard Frappe WhatsApp webhook handler."""
	return handler()


def _handle_verification() -> Response:
	"""Respond to Meta's webhook subscription verification challenge."""
	args = getattr(frappe, "form_dict", {}) or {}
	mode = args.get("hub.mode")
	token = args.get("hub.verify_token")
	challenge = args.get("hub.challenge")

	if not mode and hasattr(frappe.local, "request") and hasattr(frappe.local.request, "args"):
		mode = frappe.local.request.args.get("hub.mode")
		token = frappe.local.request.args.get("hub.verify_token")
		challenge = frappe.local.request.args.get("hub.challenge")

	if mode != "subscribe" or not token or not challenge:
		return Response("Invalid verification request", status=400, mimetype="text/plain")

	verified = False
	if frappe.db.exists("DocType", "WA Settings"):
		settings_token = frappe.db.get_single_value("WA Settings", "webhook_verify_token")
		if settings_token and hmac.compare_digest(str(settings_token), str(token)):
			verified = True

	if not verified:
		logger.warning("Webhook verification failed: token mismatch")
		return Response("Verification token mismatch", status=403, mimetype="text/plain")

	logger.info("Webhook subscription verified successfully")
	# Return raw challenge string as text/plain
	return Response(str(challenge), status=200, mimetype="text/plain")


def _read_webhook_secret() -> str:
	field = None
	try:
		field = frappe.get_meta("WA Settings").get_field("webhook_secret")
	except Exception:
		field = None
	if getattr(field, "fieldtype", None) == "Password":
		from frappe.utils.password import get_decrypted_password

		secret = get_decrypted_password("WA Settings", "WA Settings", "webhook_secret", raise_exception=False)
		return secret if isinstance(secret, str) else ""
	secret = frappe.db.get_single_value("WA Settings", "webhook_secret")
	return secret if isinstance(secret, str) else ""


def _verify_meta_signature() -> None:
	"""Require a valid Meta App Secret signature before processing the payload."""
	secret = _read_webhook_secret()
	if not secret.strip():
		frappe.throw(_("The Meta webhook secret is not configured."), frappe.AuthenticationError)
	request = getattr(frappe.local, "request", None)
	raw = b""
	if request and hasattr(request, "get_data"):
		raw = request.get_data(cache=True, as_text=False) or b""
	_verify_signature(raw, secret)


def _verify_signature(raw: bytes, secret: str) -> None:
	header = frappe.get_request_header("X-Hub-Signature-256", "") or ""
	if not header.startswith("sha256="):
		frappe.throw(_("Missing or malformed X-Hub-Signature-256 header."), frappe.AuthenticationError)
	expected = header[len("sha256="):]
	computed = hmac.new(secret.encode("utf-8"), raw, hashlib.sha256).hexdigest()
	if not hmac.compare_digest(computed, expected):
		frappe.throw(_("HMAC-SHA256 signature mismatch."), frappe.AuthenticationError)


def _peek_payload() -> dict:
	"""Read the cached request body without consuming it for the official handler."""
	request = getattr(frappe.local, "request", None)
	raw = b""
	if request and hasattr(request, "get_data"):
		raw = request.get_data(cache=True, as_text=False) or b""
	if not raw:
		return {}
	try:
		parsed = json.loads(raw.decode("utf-8"))
	except Exception:
		return {}
	return parsed if isinstance(parsed, dict) else {}
