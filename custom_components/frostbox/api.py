"""Client for the FrostBox household API."""

import asyncio
from urllib.parse import urlsplit
from uuid import uuid4

from aiohttp import ClientError, ClientSession, ClientTimeout


class FrostBoxError(Exception):
    """A FrostBox request failed."""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status


def api_url(value: str) -> str:
    """Use a Firebase HTTPS endpoint and keep the credential out of the URL."""
    parsed = urlsplit(value.strip())
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or not parsed.hostname.endswith(".cloudfunctions.net")
        or parsed.netloc != parsed.hostname
        or parsed.path.rstrip("/") != "/frostBoxHomeAssistantApi"
        or parsed.query
        or parsed.fragment
    ):
        raise ValueError("Invalid FrostBox API URL")
    return parsed.geturl().rstrip("/")


class FrostBoxApi:
    """Access FrostBox as a scoped household connection."""

    def __init__(self, session: ClientSession, url: str, token: str) -> None:
        self.session = session
        self.url = api_url(url)
        self._token = token.strip()

    async def request(self, method, path, *, params=None, body=None, request_id=None):
        headers = {"Authorization": f"Bearer {self._token}"}
        if method != "GET":
            headers["Idempotency-Key"] = request_id or uuid4().hex
        for attempt in range(2):
            try:
                async with self.session.request(
                    method, f"{self.url}/v1/{path}", params=params, json=body,
                    headers=headers, timeout=ClientTimeout(total=10),
                    allow_redirects=False,
                ) as response:
                    if response.status >= 500 or response.status == 429:
                        raise FrostBoxError(503, "FrostBox svarer ikke. Prøv igen.")
                    if 300 <= response.status < 400:
                        raise FrostBoxError(400, "FrostBox returnerede en ugyldig omdirigering.")
                    payload = await response.json()
                    if response.status >= 400:
                        raise FrostBoxError(response.status, payload.get("message", "FrostBox afviste handlingen."))
                    return payload
            except (ClientError, TimeoutError, ValueError):
                if attempt:
                    raise FrostBoxError(503, "FrostBox svarer ikke. Prøv igen.") from None
            except FrostBoxError as error:
                if error.status != 503 or attempt:
                    raise
            await asyncio.sleep(0.35)
        raise FrostBoxError(503, "FrostBox svarer ikke. Prøv igen.")

    async def pages(self, path, **params):
        rows = []
        cursor = None
        while True:
            page = await self.request(
                "GET", path, params={**params, **({"cursor": cursor} if cursor else {})},
            )
            rows.extend(page["items"])
            next_cursor = page.get("next_cursor")
            if not next_cursor:
                return rows
            if next_cursor == cursor:
                raise FrostBoxError(503, "FrostBox returnerede en ugyldig side.")
            cursor = next_cursor
