import unicodedata
from hashlib import sha256

from redis.asyncio import Redis

from app.modules.detection.contract import DetectionContext, DetectionResult

WINDOW_SECONDS = 60
THRESHOLD = 4
DEDUP_TTL_SECONDS = 24 * 60 * 60


def normalize_message(message: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", message).casefold().split())


def digest(value: str) -> str:
    return sha256(value.encode("utf-8")).hexdigest()


class MessageRepetitionDetector:
    def __init__(self, redis: Redis):
        self.redis = redis

    async def detect(self, context: DetectionContext) -> DetectionResult:
        normalized = normalize_message(context.message_content)
        message_hash = digest(normalized)
        key = (
            f"repeat:{context.account_id}:{context.channel_id}:{context.session_id}:"
            f"{context.source}:{digest(context.twitch_user_id)}:{message_hash}"
        )
        now = context.received_clock
        cutoff = now - WINDOW_SECONDS
        if not normalized:
            return DetectionResult(4, False, {}, "DETERMINISTIC")

        async with self.redis.pipeline(transaction=True) as pipe:
            pipe.zremrangebyscore(key, "-inf", cutoff)
            pipe.zadd(key, {digest(context.message_id): now}, nx=True)
            pipe.zcount(key, f"({cutoff}", now)
            pipe.expire(key, 2 * WINDOW_SECONDS)
            _, _, count, _ = await pipe.execute()

        return DetectionResult(
            rule_id=4,
            detected=count >= THRESHOLD,
            evidence={
                "normalized_hash": message_hash,
                "count_in_window": count,
                "window_seconds": WINDOW_SECONDS,
            },
            detected_by="DETERMINISTIC",
        )


def dedup_key(context: DetectionContext) -> str:
    return f"dedup:{context.account_id}:{context.channel_id}:{context.source}:{digest(context.message_id)}"


async def register_delivery(
    redis: Redis,
    context: DetectionContext,
    metrics_ttl: int,
    *,
    queue_full: bool = False,
    live: bool = False,
) -> int:
    return await redis.eval(
        """
        local full = ARGV[3] == '1'
        if redis.call('EXISTS', KEYS[1]) == 1 then
            redis.call('HINCRBY', KEYS[2], 'messages_received', 1)
            redis.call('HINCRBY', KEYS[2], 'duplicate_messages', 1)
            redis.call('EXPIRE', KEYS[2], ARGV[2])
            return 0
        end
        if full and ARGV[4] == '0' then return -1 end
        redis.call('SET', KEYS[1], '1', 'EX', ARGV[1])
        redis.call('HINCRBY', KEYS[2], 'messages_received', 1)
        redis.call('EXPIRE', KEYS[2], ARGV[2])
        if full then
            redis.call('HINCRBY', KEYS[2], 'dropped_messages', 1)
            return -1
        end
        return 1
    """,
        2,
        dedup_key(context),
        f"metrics:{context.session_id}",
        DEDUP_TTL_SECONDS,
        metrics_ttl,
        int(queue_full),
        int(live),
    )
