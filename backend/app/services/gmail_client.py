"""The few Gmail and Google OAuth calls we need, over httpx. Read-only (FR-EMAIL-10).

Nothing here logs: URLs, tokens and message content must never reach the logs.
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from html import unescape
from typing import Any
from urllib.parse import urlencode

import httpx

SCOPE = "https://www.googleapis.com/auth/gmail.readonly"
AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"  # noqa: S105 - a public address
REVOKE_URL = "https://oauth2.googleapis.com/revoke"
API_URL = "https://gmail.googleapis.com/gmail/v1/users/me/messages"
TIMEOUT_SECONDS = 20.0


class GmailError(Exception):
    """Google could not be reached or refused the request."""


class GmailAuthError(GmailError):
    """The grant is no longer valid; the user has to connect again."""


@dataclass(frozen=True)
class Tokens:
    access_token: str
    expires_in: int
    refresh_token: str | None
    scopes: str


@dataclass(frozen=True)
class Message:
    id: str
    thread_id: str
    sender: str
    subject: str
    received_at: datetime
    snippet: str


class GmailClient:
    def __init__(
        self,
        *,
        client_id: str,
        client_secret: str,
        redirect_uri: str,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._client_id = client_id
        self._client_secret = client_secret
        self._redirect_uri = redirect_uri
        self._transport = transport

    def authorization_url(self, state: str) -> str:
        query = urlencode(
            {
                "client_id": self._client_id,
                "redirect_uri": self._redirect_uri,
                "response_type": "code",
                "scope": SCOPE,
                "access_type": "offline",
                "prompt": "consent",
                "state": state,
            }
        )
        return f"{AUTH_URL}?{query}"

    async def _request(self, method: str, url: str, **options: Any) -> dict[str, Any]:
        try:
            async with httpx.AsyncClient(
                transport=self._transport, timeout=TIMEOUT_SECONDS
            ) as client:
                response = await client.request(method, url, **options)
        except httpx.HTTPError as exc:
            raise GmailError("connection failed") from exc
        if response.status_code == 401 or (
            url == TOKEN_URL and response.status_code == 400 and "invalid_grant" in response.text
        ):
            raise GmailAuthError("authorization refused")
        if response.is_error:
            raise GmailError(f"HTTP {response.status_code}")
        if not response.content:
            return {}
        body: dict[str, Any] = response.json()
        return body

    async def _token_request(self, data: dict[str, str]) -> Tokens:
        body = await self._request(
            "POST",
            TOKEN_URL,
            data={**data, "client_id": self._client_id, "client_secret": self._client_secret},
        )
        return Tokens(
            access_token=body["access_token"],
            expires_in=int(body.get("expires_in", 3600)),
            refresh_token=body.get("refresh_token"),
            scopes=body.get("scope", ""),
        )

    async def exchange_code(self, code: str) -> Tokens:
        return await self._token_request(
            {"code": code, "grant_type": "authorization_code", "redirect_uri": self._redirect_uri}
        )

    async def refresh(self, refresh_token: str) -> Tokens:
        return await self._token_request(
            {"refresh_token": refresh_token, "grant_type": "refresh_token"}
        )

    async def revoke(self, token: str) -> None:
        await self._request("POST", REVOKE_URL, data={"token": token})

    async def list_message_ids(self, access_token: str, *, query: str, limit: int) -> list[str]:
        """Newest first."""
        body = await self._request(
            "GET",
            API_URL,
            params={"q": query, "maxResults": limit},
            headers={"Authorization": f"Bearer {access_token}"},
        )
        return [entry["id"] for entry in body.get("messages", [])]

    async def get_message(self, access_token: str, message_id: str) -> Message:
        """Headers and Gmail's snippet only; the body is never requested (FR-EMAIL-5)."""
        body = await self._request(
            "GET",
            f"{API_URL}/{message_id}",
            params={"format": "metadata", "metadataHeaders": ["From", "Subject"]},
            headers={"Authorization": f"Bearer {access_token}"},
        )
        headers = {
            header["name"].lower(): header["value"]
            for header in body.get("payload", {}).get("headers", [])
        }
        return Message(
            id=body["id"],
            thread_id=body.get("threadId", body["id"]),
            sender=headers.get("from", ""),
            subject=headers.get("subject", ""),
            received_at=datetime.fromtimestamp(int(body["internalDate"]) / 1000, tz=UTC),
            snippet=unescape(body.get("snippet", "")),
        )
