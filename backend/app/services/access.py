import hmac
import time
from collections import OrderedDict
from fastapi import Depends, HTTPException, Request
from fastapi.security import APIKeyHeader
from redis.asyncio import Redis
from redis.exceptions import RedisError
from app.config.settings import settings

header = APIKeyHeader(name="X-Admin-Key", auto_error=False)


def require_admin(key: str | None = Depends(header)):
    expected = settings.ADMIN_API_KEY
    if not expected or not key or not hmac.compare_digest(key.encode(), expected.get_secret_value().encode()):
        raise HTTPException(403, "Admin credentials required.")


_local = OrderedDict()


async def limit_paid_calls(request: Request):
    chat = request.url.path.endswith("/chat/stream")
    limit = settings.CHAT_PER_MINUTE if chat else settings.PROBES_PER_MINUTE
    host = request.client.host if request.client else "unknown"
    key = f"paid:{chat}:{host}:{int(time.time() // 60)}"
    try:
        async with Redis.from_url(settings.REDIS_URL, socket_connect_timeout=1, socket_timeout=1) as redis:
            async with redis.pipeline(transaction=True) as pipe:
                count, _ = await pipe.incr(key).expire(key, 120).execute()
    except (RedisError, OSError):
        if settings.ENVIRONMENT != "development":
            raise HTTPException(503, "Rate limiter unavailable.") from None
        count = _local[key] = _local.get(key, 0) + 1
        if len(_local) > 4096:
            _local.popitem(last=False)
    if count > limit:
        raise HTTPException(429, "Too many requests.", headers={"Retry-After": "60"})
