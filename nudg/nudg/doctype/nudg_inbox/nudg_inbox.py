# Copyright (c) 2026, Nudg and contributors
# For license information, please see license.txt

from __future__ import annotations

import secrets
from urllib.parse import urlparse

from frappe.model.document import Document


class NudgInbox(Document):
	def before_insert(self) -> None:
		self._ensure_tokens()

	def validate(self) -> None:
		self._ensure_tokens()

	def _ensure_tokens(self) -> None:
		if not self.website_token:
			self.website_token = f"wgt_{secrets.token_urlsafe(18)}"
		if not self.hmac_secret:
			self.hmac_secret = secrets.token_urlsafe(32)

	def allowed_origins(self) -> list[str]:
		raw = (self.allowed_domains or "").replace(",", "\n").splitlines()
		return [line.strip().lower() for line in raw if line.strip()]

	def allows_origin(self, origin: str | None) -> bool:
		domains = self.allowed_origins()
		if not domains:
			return True
		if not origin:
			return False
		host = (urlparse(origin).hostname or origin).strip().lower()
		for allowed in domains:
			allowed_host = (urlparse(allowed).hostname or allowed).strip().lower()
			if host == allowed_host or host.endswith(f".{allowed_host}"):
				return True
		return False

	def to_public_config(self) -> dict:
		return {
			"inbox_name": self.inbox_name,
			"welcome_title": self.welcome_title or self.inbox_name,
			"welcome_tagline": self.welcome_tagline or "Ask us anything. We typically reply in a few minutes.",
			"widget_color": self.widget_color or "#16a34a",
			"pre_chat_enabled": bool(self.pre_chat_enabled),
			"whatsapp_enabled": bool(self.whatsapp_fallback_account),
		}
