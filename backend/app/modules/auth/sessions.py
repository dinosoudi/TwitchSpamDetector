import hashlib
import hmac
import json
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from fastapi import Request, Response
from redis.asyncio import Redis

from app.core.config import Settings
from app.core.exceptions import AppError
from app.modules.detection.ml.models import Profile

SESSION_COOKIE = "tsd_session"
STATE_COOKIE = "tsd_oauth_browser"
IDLE = 8 * 3600
ABSOLUTE = 24 * 3600
STATE_TTL = 600


def opaque() -> str:
    return secrets.token_urlsafe(32)


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


@dataclass(frozen=True)
class WebSession:
    account_id: UUID
    csrf: str
    expires_at: datetime
    synthetic: bool
    key: str
    profile: Profile = "deterministic"


class SessionStore:
    def __init__(self, redis: Redis, settings: Settings):
        self.redis = redis
        self.settings = settings

    async def issue(
        self,
        account: UUID,
        response: Response,
        *,
        synthetic: bool = False,
        profile: Profile = "deterministic",
    ) -> WebSession:
        cookie = opaque()
        csrf = opaque()
        expires = int(datetime.now(UTC).timestamp()) + ABSOLUTE
        key = f"auth:session:{digest(cookie)}"
        await self.redis.eval(
            """
            local old = redis.call('GET', KEYS[1])
            if old then redis.call('DEL', old) end
            redis.call('SET', KEYS[2], ARGV[1], 'EX', ARGV[2])
            redis.call('SET', KEYS[1], KEYS[2], 'EX', ARGV[3])
        """,
            2,
            f"auth:account:{account}",
            key,
            json.dumps(
                {
                    "account": str(account),
                    "csrf": csrf,
                    "expires": expires,
                    "synthetic": synthetic,
                    "profile": profile,
                }
            ),
            IDLE,
            ABSOLUTE,
        )
        response.set_cookie(
            SESSION_COOKIE,
            cookie,
            max_age=ABSOLUTE,
            httponly=True,
            secure=self.settings.secure_cookies,
            samesite="lax",
        )
        return WebSession(
            account, csrf, datetime.fromtimestamp(expires, UTC), synthetic, key, profile
        )

    async def read(self, request: Request) -> WebSession:
        raw = request.cookies.get(SESSION_COOKIE)
        if not raw or len(raw) != 43:
            raise AppError("SESSION_REQUIRED", "A valid session is required", 401)
        key = f"auth:session:{digest(raw)}"
        value = await self.redis.get(key)
        if value:
            data = json.loads(value)
            account = UUID(data["account"])
            current = await self.redis.get(f"auth:account:{account}")
            remaining = data["expires"] - int(datetime.now(UTC).timestamp())
            if current == key and remaining > 0:
                session = WebSession(
                    account,
                    data["csrf"],
                    datetime.fromtimestamp(data["expires"], UTC),
                    data["synthetic"],
                    key,
                    data.get("profile", "deterministic"),
                )
                if request.method not in {"GET", "HEAD", "OPTIONS"}:
                    origin = request.headers.get("Origin", "")
                    csrf = request.headers.get("X-CSRF-Token", "")
                    if origin != self.settings.app_origin or not hmac.compare_digest(
                        csrf.encode(), session.csrf.encode()
                    ):
                        raise AppError(
                            "CSRF_INVALID", "Origin or CSRF token is invalid", 403
                        )
                await self.redis.expire(key, min(remaining, IDLE))
                return session
        raise AppError("SESSION_REQUIRED", "A valid session is required", 401)

    async def invalidate(self, account: UUID) -> None:
        key = await self.redis.getdel(f"auth:account:{account}")
        if key:
            await self.redis.delete(key)

    async def active(self, account: UUID) -> bool:
        key = await self.redis.get(f"auth:account:{account}")
        return bool(key and await self.redis.exists(key))

    async def create_state(self, response: Response, pending: dict) -> str:
        state, browser = opaque(), opaque()
        await self.redis.set(
            f"oauth:state:{digest(state)}",
            json.dumps({**pending, "browser": digest(browser)}),
            ex=STATE_TTL,
        )
        response.set_cookie(
            STATE_COOKIE,
            browser,
            max_age=STATE_TTL,
            httponly=True,
            secure=self.settings.secure_cookies,
            samesite="lax",
        )
        return state

    async def consume_state(self, request: Request, state: str | None) -> dict:
        browser = request.cookies.get(STATE_COOKIE)
        if state and len(state) == 43 and browser and len(browser) == 43:
            key = f"oauth:state:{digest(state)}"
            # Verify the browser and consume in the same transaction.
            value = await self.redis.eval(
                """
                local value = redis.call('GET', KEYS[1])
                if value and cjson.decode(value).browser == ARGV[1] then
                    redis.call('DEL', KEYS[1])
                    return value
                end
                return false
            """,
                1,
                key,
                digest(browser),
            )
            if value:
                return json.loads(value)
        raise AppError("OAUTH_STATE_INVALID", "OAuth state is invalid or expired", 400)
