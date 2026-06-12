import time
import uuid

from fastapi import HTTPException, status


async def check_rate_limit(redis_client, user_id: str, limit: int, window_seconds: int = 60) -> dict:
    now = time.time()
    key = f"rate:{user_id}"
    await redis_client.zremrangebyscore(key, 0, now - window_seconds)
    current = await redis_client.zcard(key)

    if current >= limit:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail={
                "error": "rate_limit_exceeded",
                "limit": limit,
                "window_seconds": window_seconds,
            },
            headers={"Retry-After": str(window_seconds)},
        )

    member = f"{now}:{uuid.uuid4().hex}"
    await redis_client.zadd(key, {member: now})
    await redis_client.expire(key, window_seconds)
    return {"limit": limit, "remaining": max(0, limit - current - 1)}
