# Copyright (c) 2026, Nudg and contributors
# For license information, please see license.txt

from __future__ import annotations

import unittest
from unittest.mock import patch

from nudg.integrations import coexistence
from nudg.integrations import embedded_signup


class TestCoexistence(unittest.TestCase):
	def test_business_app_event_skips_cloud_registration(self):
		self.assertTrue(coexistence.on_business_app(False, "CLOUD_API", signup_event=True))

	def test_cloud_api_opt_in_without_business_app_event(self):
		"""Default Embedded Signup (business_app=0) stays Cloud API when the phone is not on biz app."""
		self.assertFalse(coexistence.on_business_app(False, "CLOUD_API", signup_event=False))

	def test_phone_on_the_business_app_is_coexistence(self):
		self.assertTrue(coexistence.on_business_app(True, "CLOUD_API"))
		self.assertTrue(coexistence.on_business_app(False, "SMB"))
		self.assertFalse(coexistence.on_business_app(False, "CLOUD_API"))

	def test_history_keeps_who_sent_each_message(self):
		parsed = coexistence.parse_history({
			"metadata": {"display_phone_number": "15550783881", "phone_number_id": "1065"},
			"history": [{
				"metadata": {"phase": 0, "chunk_order": 1, "progress": 55},
				"threads": [{
					"id": "16505551234",
					"messages": [
						{
							"from": "15550783881",
							"id": "wamid.out",
							"timestamp": "1739230955",
							"type": "text",
							"text": {"body": "Here is the update"},
							"history_context": {"status": "READ"},
						},
						{
							"from": "16505551234",
							"id": "wamid.in",
							"timestamp": "1739230970",
							"type": "text",
							"text": {"body": "Thanks"},
							"history_context": {"status": "READ"},
						},
						{
							"from": "15550783881",
							"id": "wamid.media",
							"timestamp": "1739230971",
							"type": "media_placeholder",
							"history_context": {"status": "PLAYED"},
						},
					],
				}],
			}],
		})
		by_id = {row["message_id"]: row for row in parsed["messages"]}
		self.assertEqual(parsed["progress"], 55)
		self.assertFalse(parsed["declined"])
		self.assertEqual(by_id["wamid.out"]["direction"], "Outgoing")
		self.assertEqual(by_id["wamid.out"]["status"], "Read")
		self.assertEqual(by_id["wamid.in"]["direction"], "Incoming")
		self.assertEqual(by_id["wamid.media"]["content"], "[Media]")

	def test_media_follow_up_can_replace_a_placeholder(self):
		parsed = coexistence.parse_history({
			"metadata": {"display_phone_number": "15550783881", "phone_number_id": "1065"},
			"messages": [{
				"from": "16505551234",
				"id": "wamid.media",
				"timestamp": "1738796547",
				"type": "image",
				"image": {"caption": "Black Prince", "id": "2423"},
			}],
		})
		row = parsed["messages"][0]
		self.assertEqual(row["content"], "Black Prince")
		self.assertTrue(row["fill_only"])
		self.assertTrue(coexistence._should_fill("[Media]", "Black Prince"))
		self.assertFalse(coexistence._should_fill("Already here", "Black Prince"))

	def test_declined_history_is_marked(self):
		parsed = coexistence.parse_history({
			"history": [{
				"errors": [{
					"code": 2593109,
					"title": "History sync is turned off by the business from the WhatsApp Business App",
				}],
			}],
		})
		self.assertTrue(parsed["declined"])
		self.assertEqual(parsed["messages"], [])

	def test_phone_echo_is_outgoing(self):
		rows = coexistence.parse_echoes({
			"message_echoes": [{
				"from": "15550783881",
				"to": "16505551234",
				"id": "wamid.echo",
				"timestamp": "1700255121",
				"type": "text",
				"text": {"body": "Sent from the phone"},
			}],
		})
		self.assertEqual(rows[0]["direction"], "Outgoing")
		self.assertEqual(rows[0]["customer"], "16505551234")
		self.assertEqual(rows[0]["content"], "Sent from the phone")

	def test_contact_remove_is_separate_from_add(self):
		rows = coexistence.parse_contacts({
			"state_sync": [
				{
					"type": "contact",
					"action": "add",
					"contact": {"full_name": "Pablo Morales", "phone_number": "16505551234"},
				},
				{"type": "contact", "action": "remove", "contact": {"phone_number": "16505551234"}},
			],
		})
		self.assertEqual(rows[0]["name"], "Pablo Morales")
		self.assertEqual(rows[1]["action"], "remove")

	@patch("nudg.integrations.embedded_signup.register_phone")
	@patch("nudg.integrations.embedded_signup.subscribe_app")
	def test_coexistence_does_not_register_the_phone(self, subscribe, register):
		subscribed, registered, warnings = embedded_signup._finish_cloud(
			"100", "200", "token", "", "v23.0", skip_register=True
		)
		self.assertTrue(subscribed)
		self.assertTrue(registered)
		self.assertEqual(warnings, [])
		subscribe.assert_called_once()
		register.assert_not_called()

	@patch("nudg.integrations.coexistence.save_message")
	@patch("nudg.integrations.site_store.account_for_phone", return_value="ACC")
	def test_echo_webhook_is_stored_as_outgoing(self, _account, save):
		coexistence.consume({
			"entry": [{
				"id": "1022",
				"changes": [{
					"field": "smb_message_echoes",
					"value": {
						"metadata": {"phone_number_id": "1065", "display_phone_number": "15550783881"},
						"message_echoes": [{
							"from": "15550783881",
							"to": "16505551234",
							"id": "wamid.echo",
							"timestamp": "1700255121",
							"type": "text",
							"text": {"body": "Sent from the phone"},
						}],
					},
				}],
			}],
		})
		row = save.call_args.args[1]
		self.assertEqual(save.call_args.args[0], "ACC")
		self.assertEqual(row["direction"], "Outgoing")

	def test_history_and_echoes_handle_all_message_types(self):
		parsed = coexistence.parse_history({
			"metadata": {"display_phone_number": "15550783881", "phone_number_id": "1065"},
			"history": [{
				"metadata": {"progress": 100},
				"threads": [{
					"id": "16505551234",
					"messages": [
						{
							"from": "15550783881",
							"id": "wamid.tpl",
							"timestamp": "1739230955",
							"type": "template",
							"template": {
								"name": "order_update",
								"language": {"code": "en_US"},
								"components": [
									{"type": "header", "parameters": [{"type": "text", "text": "Nagaraju"}]},
									{"type": "body", "parameters": [{"type": "text", "text": "ORD-42"}]},
								],
							},
						},
						{
							"from": "16505551234",
							"id": "wamid.btn",
							"timestamp": "1739230956",
							"type": "button",
							"button": {"text": "Yes, confirm"},
						},
						{
							"from": "16505551234",
							"id": "wamid.interactive_reply",
							"timestamp": "1739230957",
							"type": "interactive",
							"interactive": {"type": "button_reply", "button_reply": {"id": "ok", "title": "Proceed"}},
						},
						{
							"from": "15550783881",
							"id": "wamid.interactive_out",
							"timestamp": "1739230958",
							"type": "interactive",
							"interactive": {
								"header": {"text": "Menu"},
								"body": {"text": "Choose an option"},
								"footer": {"text": "Reply below"},
							},
						},
						{
							"from": "16505551234",
							"id": "wamid.react",
							"timestamp": "1739230959",
							"type": "reaction",
							"reaction": {"message_id": "wamid.tpl", "emoji": "👍"},
						},
						{
							"from": "16505551234",
							"id": "wamid.loc",
							"timestamp": "1739230960",
							"type": "location",
							"location": {"name": "Office", "address": "123 Main St", "latitude": 12.9, "longitude": 77.6},
						},
						{
							"from": "16505551234",
							"id": "wamid.contact",
							"timestamp": "1739230961",
							"type": "contacts",
							"contacts": [{"name": {"formatted_name": "Alice"}}],
						},
						{
							"from": "16505551234",
							"id": "wamid.order",
							"timestamp": "1739230962",
							"type": "order",
							"order": {"product_items": [{"product_retailer_id": "sku-1", "quantity": 2}]},
						},
						{
							"from": "16505551234",
							"id": "wamid.doc",
							"timestamp": "1739230963",
							"type": "document",
							"document": {"id": "media-1", "mime_type": "application/pdf", "filename": "invoice.pdf"},
						},
						{
							"from": "16505551234",
							"id": "wamid.unsup",
							"timestamp": "1739230964",
							"type": "unsupported",
							"errors": [{"code": 131051, "title": "Message type is currently not supported"}],
						},
					],
				}],
			}],
		})
		by_id = {row["message_id"]: row for row in parsed["messages"]}
		self.assertEqual(by_id["wamid.tpl"]["is_template"], 1)
		self.assertEqual(by_id["wamid.tpl"]["template_name"], "order_update")
		self.assertEqual(by_id["wamid.tpl"]["template_language"], "en_US")
		self.assertEqual(by_id["wamid.tpl"]["content"], "[Template: order_update] Nagaraju, ORD-42")
		self.assertEqual(by_id["wamid.btn"]["content"], "Yes, confirm")
		self.assertEqual(by_id["wamid.interactive_reply"]["content"], "Proceed")
		self.assertEqual(by_id["wamid.interactive_out"]["content"], "Menu\nChoose an option\nReply below")
		self.assertEqual(by_id["wamid.react"]["content"], "👍")
		self.assertEqual(by_id["wamid.react"]["reaction"], "👍")
		self.assertEqual(by_id["wamid.react"]["context_message_id"], "wamid.tpl")
		self.assertEqual(by_id["wamid.loc"]["content"], "[Location] Office - 123 Main St")
		self.assertEqual(by_id["wamid.contact"]["content"], "[Contact] Alice")
		self.assertEqual(by_id["wamid.order"]["content"], "[Order: 1 item(s)]")
		self.assertEqual(by_id["wamid.doc"]["content"], "[document]")
		self.assertEqual(by_id["wamid.doc"]["media_id"], "media-1")
		self.assertEqual(by_id["wamid.doc"]["media_url"], "invoice.pdf")
		self.assertIn("[unsupported]", by_id["wamid.unsup"]["content"])

	def test_resolve_template_renders_body_parameters(self):
		fake_db = unittest.mock.MagicMock()
		fake_db.exists.return_value = True
		fake_db.get_value.return_value = {"name": "WA-TPL-1", "message": "Hi, your order {{1}} is ready."}
		with patch.object(coexistence.frappe, "db", fake_db):
			name, rendered = coexistence._resolve_template(
				"ACC",
				{
					"is_template": 1,
					"template_name": "order_update",
					"template_language": "en_US",
					"template_body_parameters": '["ORD-42"]',
					"content": "[Template: order_update] ORD-42",
				},
			)
		self.assertEqual(name, "WA-TPL-1")
		self.assertEqual(rendered, "Hi, your order ORD-42 is ready.")
