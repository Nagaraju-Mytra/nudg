# Copyright (c) 2026, Nudg and contributors
# For license information, please see license.txt

from __future__ import annotations

import hashlib
import hmac
import json
import unittest
from unittest.mock import MagicMock, patch

import frappe
from werkzeug.wrappers import Response

from nudg.integrations import webhook


class TestWebhookReceiver(unittest.TestCase):
	"""Unit tests verifying webhook GET challenge verification and POST HMAC ingestion."""

	def setUp(self):
		super().setUp()
		self._saved = {}
		for name in ("flags", "session", "db", "request", "form_dict", "response", "lang"):
			self._saved[name] = getattr(frappe.local, name, None)
		self._saved_cache = getattr(frappe, "cache", None)

		frappe.local.flags = frappe._dict(mute_messages=True, in_test=True)
		frappe.local.session = frappe._dict(user="Guest", data=frappe._dict())
		frappe.local.lang = "en"
		frappe.local.db = MagicMock()
		frappe.local.response = frappe._dict()
		frappe.local.form_dict = frappe._dict()

		frappe.cache = MagicMock()
		frappe.cache.hget.return_value = {}

		# Default mock request
		self.mock_request = MagicMock()
		self.mock_request.method = "GET"
		self.mock_request.args = {}
		self.mock_request.get_data.return_value = b""
		frappe.local.request = self.mock_request

	def tearDown(self):
		frappe.cache = self._saved_cache
		for name in ("flags", "session", "db", "request", "form_dict", "response", "lang"):
			val = self._saved.get(name)
			if val is not None:
				setattr(frappe.local, name, val)
			else:
				try:
					delattr(frappe.local, name)
				except AttributeError:
					pass
		super().tearDown()

	# -------------------------------------------------------------------------
	# 1. GET Challenge Verification Tests
	# -------------------------------------------------------------------------

	def test_get_challenge_verification_success(self):
		"""GET with valid hub.mode and verify_token returns raw challenge text/plain."""
		frappe.form_dict = frappe._dict({
			"hub.mode": "subscribe",
			"hub.verify_token": "correct_token_123",
			"hub.challenge": "1155993388",
		})
		frappe.local.request.method = "GET"

		frappe.db.exists.side_effect = lambda dt, filters=None: dt in ("DocType", "WA Settings")
		frappe.db.get_single_value.return_value = "correct_token_123"

		resp = webhook.handler()
		self.assertIsInstance(resp, Response)
		self.assertEqual(resp.status_code, 200)
		self.assertEqual(resp.mimetype, "text/plain")
		self.assertEqual(resp.get_data(as_text=True), "1155993388")

	def test_get_challenge_verification_token_mismatch(self):
		"""GET with incorrect verify token returns 403."""
		frappe.form_dict = frappe._dict({
			"hub.mode": "subscribe",
			"hub.verify_token": "wrong_token",
			"hub.challenge": "1155993388",
		})
		frappe.local.request.method = "GET"

		frappe.db.exists.return_value = True
		frappe.db.get_value.return_value = None  # No channel matches
		frappe.db.get_single_value.return_value = "correct_token_123"

		resp = webhook.handler()
		self.assertIsInstance(resp, Response)
		self.assertEqual(resp.status_code, 403)
		self.assertIn("mismatch", resp.get_data(as_text=True))

	def test_get_challenge_invalid_mode(self):
		"""GET with invalid mode returns 400."""
		frappe.form_dict = frappe._dict({
			"hub.mode": "invalid_mode",
			"hub.verify_token": "correct_token_123",
			"hub.challenge": "1155993388",
		})
		frappe.local.request.method = "GET"

		resp = webhook.handler()
		self.assertIsInstance(resp, Response)
		self.assertEqual(resp.status_code, 400)

	def test_post_without_configured_secret_is_rejected_before_dispatch(self):
		self.mock_request.method = "POST"
		frappe.db.get_single_value.return_value = ""
		with patch("nudg.integrations.coexistence.consume") as consume:
			with self.assertRaises(frappe.AuthenticationError):
				webhook.handler()
		consume.assert_not_called()

	def test_post_bad_signature_is_rejected_before_dispatch(self):
		self.mock_request.method = "POST"
		frappe.db.get_single_value.return_value = "test-secret"
		self.mock_request.get_data.return_value = b'{"entry": []}'
		with patch("frappe.get_request_header", return_value="sha256=invalid"), \
			patch("nudg.integrations.coexistence.consume") as consume:
			with self.assertRaises(frappe.AuthenticationError):
				webhook.handler()
		consume.assert_not_called()

	def test_valid_signed_payload_preserves_raw_data_and_delegates(self):
		payload = {"entry": [{"changes": [{"field": "messages", "value": {"messages": [{"id": "m1"}]}}]}]}
		raw = json.dumps(payload).encode("utf-8")
		frappe.db.get_single_value.return_value = "test-secret"
		self.mock_request.method = "POST"
		self.mock_request.get_data.return_value = raw
		signature = "sha256=" + hmac.new(b"test-secret", raw, hashlib.sha256).hexdigest()
		with patch("frappe.get_request_header", return_value=signature), \
			patch("nudg.integrations.site_store.payload_is_remote", return_value=False), \
			patch("whatsapp.whatsapp.webhook.handler", return_value="ok") as official:
			self.assertEqual(webhook.handler(), "ok")
		self.assertEqual(frappe.flags.nudg_webhook_payload, payload)
		official.assert_called_once_with()

	def test_dispatch_error_propagates_for_retry(self):
		self.mock_request.method = "POST"
		with patch.object(webhook, "_verify_meta_signature"), \
			patch("whatsapp.whatsapp.webhook.handler", side_effect=RuntimeError("storage unavailable")):
			with self.assertRaisesRegex(RuntimeError, "storage unavailable"):
				webhook.handler()
