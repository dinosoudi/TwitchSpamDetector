import asyncio
import json
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from time import monotonic
from urllib.parse import urlsplit

from websockets.asyncio.client import ClientConnection, connect
from websockets.exceptions import WebSocketException

from app.core.exceptions import AppError
from app.modules.twitch.client import TwitchError

EVENTSUB_URL = "wss://eventsub.wss.twitch.tv/ws"


class SubscriptionRevoked(Exception):
    pass


@dataclass(frozen=True)
class ChatMessage:
    message_id: str
    user_id: str
    username: str
    content: str
    protected: bool


def chat_message(frame: dict, broadcaster: str) -> ChatMessage | None:
    payload = frame["payload"]
    if payload["subscription"]["type"] != "channel.chat.message":
        return None
    event = payload["event"]
    if event["broadcaster_user_id"] != broadcaster:
        return None
    message_id, user_id, username, content = (
        event["message_id"],
        event["chatter_user_id"],
        event["chatter_user_login"],
        event["message"]["text"],
    )
    if not all(
        isinstance(value, str) and value and "\x00" not in value and len(value) <= limit
        for value, limit in zip(
            (message_id, user_id, username, content), (128, 128, 100, 4000)
        )
    ):
        return None
    protected = any(
        badge.get("set_id") in {"broadcaster", "moderator"}
        for badge in event.get("badges", [])
    )
    foreign_shared_chat = event.get("source_broadcaster_user_id") not in {
        None,
        broadcaster,
    }
    return ChatMessage(
        message_id, user_id, username, content, protected or foreign_shared_chat
    )


def reconnect_url(value: str) -> str:
    url = urlsplit(value)
    if (
        url.scheme != "wss"
        or url.netloc != "eventsub.wss.twitch.tv"
        or url.path.rstrip("/") != "/ws"
    ):
        raise ValueError("Unexpected EventSub reconnect URL")
    return value


async def frame(socket: ClientConnection, timeout: float) -> dict:
    return json.loads(await asyncio.wait_for(socket.recv(), timeout))


async def welcome(socket: ClientConnection) -> tuple[str, float]:
    received = await frame(socket, 10)
    if received["metadata"]["message_type"] != "session_welcome":
        raise ValueError("Expected EventSub welcome")
    session = received["payload"]["session"]
    return session["id"], float(session["keepalive_timeout_seconds"]) + 2


class EventSub:
    def __init__(
        self,
        subscribe: Callable[[str], Awaitable[None]],
        broadcaster: str,
        on_message: Callable[[ChatMessage], Awaitable[None]],
        on_status: Callable[[str], Awaitable[None]],
    ):
        self.subscribe = subscribe
        self.broadcaster = broadcaster
        self.on_message = on_message
        self.on_status = on_status
        self.connected_at: float | None = None

    async def run(self) -> str:
        attempt = 0
        while attempt < 5:
            if attempt:
                await self.on_status("RECONNECTING")
                await asyncio.sleep(2 ** (attempt - 1))
            self.connected_at = None
            try:
                await self.connected()
            except SubscriptionRevoked:
                return "SUBSCRIPTION_REVOKED"
            except TwitchError as error:
                if error.upstream_status in {400, 401, 403}:
                    return "SUBSCRIPTION_DENIED"
                if error.upstream_status == 429:
                    return "TWITCH_RATE_LIMIT"
            except AppError as error:
                if error.status_code == 401:
                    return "TWITCH_REAUTH_REQUIRED"
            except (OSError, WebSocketException, ValueError, KeyError, TypeError):
                pass
            if self.connected_at is not None and monotonic() - self.connected_at >= 60:
                attempt = 0
            attempt += 1
        return "EVENTSUB_DISCONNECTED"

    async def notification(self, received: dict) -> None:
        kind = received["metadata"]["message_type"]
        if kind == "revocation":
            raise SubscriptionRevoked()
        if kind == "notification":
            message = chat_message(received, self.broadcaster)
            if message:
                await self.on_message(message)

    async def open_socket(self, url: str) -> tuple[ClientConnection, str, float]:
        socket = await connect(
            url, open_timeout=10, close_timeout=2, ping_interval=None, proxy=None
        )
        try:
            session, keepalive = await welcome(socket)
            return socket, session, keepalive
        except BaseException:
            await socket.close()
            raise

    async def handover(
        self, old: ClientConnection, timeout: float, url: str
    ) -> tuple[ClientConnection, float]:
        new = asyncio.create_task(self.open_socket(url))
        pending = None
        try:
            while not new.done():
                pending = asyncio.create_task(frame(old, timeout))
                await asyncio.wait({new, pending}, return_when=asyncio.FIRST_COMPLETED)
                if pending.done():
                    try:
                        await self.notification(pending.result())
                    except (OSError, TimeoutError, WebSocketException):
                        break
            current, _, keepalive = await new
            return current, keepalive
        except BaseException:
            if not new.done():
                new.cancel()
            result = await asyncio.gather(new, return_exceptions=True)
            if isinstance(result[0], tuple):
                await result[0][0].close()
            raise
        finally:
            if pending and not pending.done():
                pending.cancel()
                await asyncio.gather(pending, return_exceptions=True)

    async def connected(self) -> None:
        socket, session, timeout = await self.open_socket(EVENTSUB_URL)
        try:
            await self.subscribe(session)
            self.connected_at = monotonic()
            await self.on_status("CONNECTED")
            while True:
                received = await frame(socket, timeout)
                if received["metadata"]["message_type"] != "session_reconnect":
                    await self.notification(received)
                    continue
                address = reconnect_url(received["payload"]["session"]["reconnect_url"])
                await self.on_status("RECONNECTING")
                previous = socket
                socket, timeout = await self.handover(previous, timeout, address)
                await previous.close()
                await self.on_status("CONNECTED")
        finally:
            await socket.close()
