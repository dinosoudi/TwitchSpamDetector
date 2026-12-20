import asyncio
from dataclasses import dataclass
from datetime import datetime
from time import time
from urllib.parse import urlencode

import httpx

from app.core.config import Settings
from app.core.exceptions import AppError

OAUTH = "https://id.twitch.tv/oauth2"
HELIX = "https://api.twitch.tv/helix"
READ_CHAT = "user:read:chat"
MANAGE_TIMEOUTS = "moderator:manage:banned_users"
READ_MODERATED = "user:read:moderated_channels"
MODERATION_SCOPES = {MANAGE_TIMEOUTS, READ_MODERATED}
MAX_TIMEOUT = 1_209_600


class TwitchError(AppError):
    def __init__(self, upstream_status: int | None = None, reset: str | None = None):
        self.upstream_status = upstream_status
        self.uncertain = (
            upstream_status is None or upstream_status == 408 or upstream_status >= 500
        )
        details = (
            {"retry_at_unix": int(reset)}
            if reset and reset.isascii() and reset.isdigit() and len(reset) <= 12
            else None
        )
        super().__init__(
            "TWITCH_RATE_LIMIT" if upstream_status == 429 else "TWITCH_ERROR",
            "Twitch rate limit reached"
            if upstream_status == 429
            else "Twitch request failed",
            429 if upstream_status == 429 else 502,
            details,
        )


@dataclass(frozen=True)
class Identity:
    user_id: str
    login: str
    scopes: frozenset[str]
    expires_in: int


@dataclass(frozen=True)
class TimeoutResult:
    created_at: datetime
    expires_at: datetime


class TwitchClient:
    def __init__(self, settings: Settings, http: httpx.AsyncClient):
        self.settings = settings
        self.http = http
        self.moderation_resets: dict[str, int] = {}

    async def request(self, method: str, url: str, **kwargs) -> dict:
        try:
            async with asyncio.timeout(10):
                response = await self.http.request(method, url, **kwargs)
        except (TimeoutError, httpx.RequestError) as error:
            raise TwitchError() from error
        if not response.is_success:
            raise TwitchError(
                response.status_code, response.headers.get("Ratelimit-Reset")
            )
        if response.status_code == 204:
            return {}
        try:
            data = response.json()
        except ValueError as error:
            raise TwitchError() from error
        if not isinstance(data, dict):
            raise TwitchError()
        return data

    def authorization_url(self, state: str, scopes: set[str], *, upgrade: bool) -> str:
        query = {
            "client_id": self.settings.twitch_client_id,
            "redirect_uri": self.settings.twitch_redirect_uri,
            "response_type": "code",
            "scope": " ".join(sorted(scopes)),
            "state": state,
        }
        if upgrade:
            query["force_verify"] = "true"
        return f"{OAUTH}/authorize?{urlencode(query)}"

    async def token(self, **grant: str) -> tuple[str, str]:
        data = await self.request(
            "POST",
            f"{OAUTH}/token",
            data={
                "client_id": self.settings.twitch_client_id,
                "client_secret": self.settings.twitch_client_secret.get_secret_value(),
                **grant,
            },
        )
        try:
            return data["access_token"], data["refresh_token"]
        except KeyError as error:
            raise TwitchError() from error

    async def validate(self, access: str) -> Identity:
        data = await self.request(
            "GET", f"{OAUTH}/validate", headers={"Authorization": f"OAuth {access}"}
        )
        try:
            if data["client_id"] != self.settings.twitch_client_id:
                raise TwitchError(401)
            return Identity(
                data["user_id"],
                data["login"],
                frozenset(data.get("scopes") or []),
                int(data["expires_in"]),
            )
        except (KeyError, TypeError, ValueError) as error:
            raise TwitchError() from error

    async def helix(self, method: str, path: str, access: str, **kwargs) -> dict:
        return await self.request(
            method,
            f"{HELIX}/{path}",
            headers={
                "Authorization": f"Bearer {access}",
                "Client-Id": self.settings.twitch_client_id,
            },
            **kwargs,
        )

    async def user(self, access: str, **lookup: str) -> dict | None:
        data = (await self.helix("GET", "users", access, params=lookup)).get("data", [])
        return data[0] if data else None

    async def moderates(self, access: str, user_id: str, broadcaster_id: str) -> bool:
        params = {"user_id": user_id, "first": "100"}
        cursors = set()
        while True:
            page = await self.helix("GET", "moderation/channels", access, params=params)
            if any(row["broadcaster_id"] == broadcaster_id for row in page["data"]):
                return True
            cursor = page.get("pagination", {}).get("cursor")
            if not cursor:
                return False
            if cursor in cursors:
                raise TwitchError()
            cursors.add(cursor)
            params["after"] = cursor

    async def subscribe_chat(
        self, access: str, user_id: str, broadcaster_id: str, session: str
    ) -> None:
        await self.helix(
            "POST",
            "eventsub/subscriptions",
            access,
            json={
                "type": "channel.chat.message",
                "version": "1",
                "condition": {
                    "broadcaster_user_id": broadcaster_id,
                    "user_id": user_id,
                },
                "transport": {"method": "websocket", "session_id": session},
            },
        )

    async def existing_ban(
        self, access: str, broadcaster: str, user: str
    ) -> dict | None:
        data = (
            await self.helix(
                "GET",
                "moderation/banned",
                access,
                params={
                    "broadcaster_id": broadcaster,
                    "user_id": user,
                },
            )
        )["data"]
        return next((entry for entry in data if entry["user_id"] == user), None)

    async def apply_timeout(
        self,
        access: str,
        broadcaster: str,
        moderator: str,
        user: str,
        duration: int,
        reason: str,
    ) -> TimeoutResult:
        if not 1 <= duration <= MAX_TIMEOUT:
            raise ValueError("Invalid Twitch timeout duration")
        response = await self.moderation_request(
            "POST",
            access,
            broadcaster,
            params={
                "broadcaster_id": broadcaster,
                "moderator_id": moderator,
            },
            json={"data": {"user_id": user, "duration": duration, "reason": reason}},
        )
        try:
            data = response["data"][0]
            if (data["broadcaster_id"], data["moderator_id"], data["user_id"]) != (
                broadcaster,
                moderator,
                user,
            ):
                raise TwitchError()
            ends = datetime.fromisoformat(data["end_time"])
            starts = datetime.fromisoformat(data["created_at"])
            if ends.tzinfo is None or starts.tzinfo is None or ends <= starts:
                raise TwitchError()
            return TimeoutResult(starts, ends)
        except (KeyError, IndexError, TypeError, ValueError) as error:
            raise TwitchError() from error

    async def revoke_timeout(
        self, access: str, broadcaster: str, moderator: str, user: str
    ) -> None:
        await self.moderation_request(
            "DELETE",
            access,
            broadcaster,
            params={
                "broadcaster_id": broadcaster,
                "moderator_id": moderator,
                "user_id": user,
            },
        )

    def require_moderation_budget(self, broadcaster: str) -> None:
        reset = self.moderation_resets.get(broadcaster, 0)
        if time() < reset:
            raise TwitchError(429, str(reset))
        self.moderation_resets.pop(broadcaster, None)

    async def moderation_request(
        self, method: str, access: str, broadcaster: str, **kwargs
    ) -> dict:
        self.require_moderation_budget(broadcaster)
        try:
            return await self.helix(method, "moderation/bans", access, **kwargs)
        except TwitchError as error:
            if error.upstream_status == 429:
                reset = (error.details or {}).get("retry_at_unix", 0)
                self.moderation_resets[broadcaster] = max(
                    int(time()) + 1, reset or int(time()) + 60
                )
            raise
