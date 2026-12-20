from asyncio import Lock
from datetime import UTC, datetime, timedelta
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5
from weakref import WeakValueDictionary

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import bindparam, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.exceptions import AppError
from app.modules.auth.sessions import SessionStore
from app.modules.twitch.client import READ_CHAT, Identity, TwitchClient, TwitchError

ACCOUNT = text("SELECT * FROM accounts WHERE id=:id")
CLEAR = text("""
    UPDATE accounts SET access_token_enc=NULL, refresh_token_enc=NULL, token_expires_at=NULL,
        scopes='[]', updated_at=now() WHERE id=:id
""")


class TokenService:
    def __init__(
        self, twitch: TwitchClient, sessions: SessionStore, db: async_sessionmaker
    ):
        self.twitch = twitch
        self.sessions = sessions
        self.db = db
        self.locks: WeakValueDictionary[UUID, Lock] = WeakValueDictionary()
        self.validated: dict[UUID, datetime] = {}

    def lock(self, account: UUID) -> Lock:
        return self.locks.setdefault(account, Lock())

    def cipher(self) -> Fernet:
        settings = self.twitch.settings
        if (
            not settings.twitch_client_id
            or not settings.twitch_client_secret.get_secret_value()
        ):
            raise AppError(
                "TWITCH_NOT_CONFIGURED", "Twitch OAuth is not configured", 503
            )
        if not settings.development and not (
            settings.app_origin.startswith("https://")
            and settings.twitch_redirect_uri.startswith("https://")
        ):
            raise AppError(
                "HTTPS_REQUIRED", "Twitch OAuth requires HTTPS in this environment", 503
            )
        try:
            return Fernet(settings.twitch_token_key.get_secret_value().encode())
        except ValueError as error:
            raise AppError(
                "TWITCH_NOT_CONFIGURED",
                "Twitch token encryption is not configured",
                503,
            ) from error

    def values(self, access: str, refresh: str, identity: Identity) -> dict:
        cipher = self.cipher()
        return {
            "access": cipher.encrypt(access.encode()),
            "refresh": cipher.encrypt(refresh.encode()),
            "expiration": datetime.now(UTC) + timedelta(seconds=identity.expires_in),
            "scopes": sorted(identity.scopes),
        }

    async def login(
        self,
        access: str,
        refresh: str,
        identity: Identity,
        display_name: str,
        response,
        expected_account: UUID | None,
        expected_key: str | None,
    ):
        identity_lock = uuid5(
            NAMESPACE_URL, f"https://id.twitch.tv/users/{identity.user_id}"
        )
        async with self.lock(identity_lock), self.db() as db:
            existing = await db.scalar(
                text("SELECT id FROM accounts WHERE twitch_user_id=:user"),
                {"user": identity.user_id},
            )
            if expected_account is not None and existing != expected_account:
                raise AppError(
                    "OAUTH_ACCOUNT_MISMATCH",
                    "Authorize moderation with the same Twitch account",
                    400,
                )
            account = existing or uuid4()
            async with self.lock(account):
                if (
                    expected_key
                    and await self.sessions.redis.get(f"auth:account:{existing}")
                    != expected_key
                ):
                    raise AppError(
                        "OAUTH_SESSION_CHANGED", "The original session has expired", 400
                    )
                account_id = await db.scalar(
                    text("""
                    INSERT INTO accounts (id,twitch_user_id,login,display_name,access_token_enc,
                                          refresh_token_enc,token_expires_at,scopes)
                    VALUES (:id,:user,:login,:name,:access,:refresh,:expiration,:scopes)
                    ON CONFLICT (twitch_user_id) DO UPDATE SET login=EXCLUDED.login,
                        display_name=EXCLUDED.display_name, access_token_enc=EXCLUDED.access_token_enc,
                        refresh_token_enc=EXCLUDED.refresh_token_enc, token_expires_at=EXCLUDED.token_expires_at,
                        scopes=EXCLUDED.scopes, updated_at=now()
                    RETURNING id
                """).bindparams(bindparam("scopes", type_=JSONB)),
                    {
                        "id": account,
                        "user": identity.user_id,
                        "login": identity.login,
                        "name": display_name,
                        **self.values(access, refresh, identity),
                    },
                )
                await db.commit()
                self.validated[account_id] = datetime.now(UTC)
                await self.sessions.issue(account_id, response)

    async def clear(self, db: AsyncSession, account: UUID) -> None:
        await self.sessions.invalidate(account)
        await db.execute(CLEAR, {"id": account})
        await db.commit()
        self.validated.pop(account, None)

    async def logout(self, account: UUID, key: str) -> bool:
        async with self.lock(account), self.db() as db:
            if await self.sessions.redis.get(f"auth:account:{account}") != key:
                return False
            await self.clear(db, account)
            return True

    async def credentials(
        self, account: UUID, *, force: bool = False
    ) -> tuple[str, Identity]:
        async with self.lock(account), self.db() as db:
            row = (await db.execute(ACCOUNT, {"id": account})).mappings().one_or_none()
            if (
                not row
                or not row["access_token_enc"]
                or not await self.sessions.active(account)
            ):
                raise AppError(
                    "SESSION_REQUIRED", "Twitch authorization is required", 401
                )
            cipher = self.cipher()
            now = datetime.now(UTC)
            expires = row["token_expires_at"]
            try:
                access = cipher.decrypt(row["access_token_enc"]).decode()
                if (
                    not force
                    and expires > now
                    and self.validated.get(account, datetime.min.replace(tzinfo=UTC))
                    > now - timedelta(hours=1)
                ):
                    return access, Identity(
                        row["twitch_user_id"],
                        row["login"],
                        frozenset(row["scopes"]),
                        int((expires - now).total_seconds()),
                    )
                try:
                    identity = await self.twitch.validate(access)
                except TwitchError as error:
                    if error.upstream_status != 401 or expires > now + timedelta(
                        seconds=5
                    ):
                        raise
                    refresh = cipher.decrypt(row["refresh_token_enc"]).decode()
                    access, refresh = await self.twitch.token(
                        grant_type="refresh_token", refresh_token=refresh
                    )
                    identity = await self.twitch.validate(access)
                    if (
                        identity.user_id != row["twitch_user_id"]
                        or READ_CHAT not in identity.scopes
                    ):
                        raise TwitchError(401)
                    await db.execute(
                        text("""
                        UPDATE accounts SET access_token_enc=:access, refresh_token_enc=:refresh,
                            token_expires_at=:expiration, scopes=:scopes, updated_at=now() WHERE id=:id
                    """).bindparams(bindparam("scopes", type_=JSONB)),
                        {"id": account, **self.values(access, refresh, identity)},
                    )
                if (
                    identity.user_id != row["twitch_user_id"]
                    or READ_CHAT not in identity.scopes
                ):
                    raise TwitchError(401)
                await db.execute(
                    text("""
                    UPDATE accounts SET scopes=:scopes, login=:login, updated_at=now() WHERE id=:id
                """).bindparams(bindparam("scopes", type_=JSONB)),
                    {
                        "id": account,
                        "scopes": sorted(identity.scopes),
                        "login": identity.login,
                    },
                )
                await db.commit()
            except TwitchError as error:
                if error.upstream_status not in {400, 401, 403}:
                    raise
                await self.clear(db, account)
                raise AppError(
                    "TWITCH_REAUTH_REQUIRED",
                    "Twitch authorization expired or was revoked",
                    401,
                ) from error
            except InvalidToken as error:
                raise AppError(
                    "TWITCH_TOKEN_UNREADABLE",
                    "Stored Twitch credentials cannot be read",
                    503,
                ) from error
            self.validated[account] = now
            return access, identity

    async def maintain(self) -> None:
        async with self.db() as db:
            accounts = (
                await db.scalars(
                    text("SELECT id FROM accounts WHERE access_token_enc IS NOT NULL")
                )
            ).all()
        for account in accounts:
            if not await self.sessions.active(account):
                async with self.lock(account), self.db() as db:
                    if not await self.sessions.active(account):
                        await self.clear(db, account)
                continue
            try:
                await self.credentials(account)
            except AppError:
                # Revocations invalidate the cookie. Transient errors are retried on the next sweep.
                continue
