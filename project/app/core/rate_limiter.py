"""Token bucket rate limiter using Redis."""

from typing import Any

import redis.asyncio as redis

from app.config import settings


class RateLimiter:
    """Token bucket rate limiter backed by Redis.

    Each key (typically an API key hash) has its own token bucket.
    The bucket refills at a constant rate up to the maximum capacity.
    """

    def __init__(self) -> None:
        self._redis: redis.Redis | None = None

    async def _get_redis(self) -> redis.Redis:
        """Get or create the Redis connection."""
        if self._redis is None:
            self._redis = redis.from_url(
                settings.redis_url,
                decode_responses=True,
            )
        return self._redis

    async def is_allowed(
        self,
        key: str,
        limit: int,
        window: int = 60,
    ) -> tuple[bool, int, int, int]:
        """Check if a request is allowed under the rate limit.

        Uses a sliding window counter approach for simplicity and accuracy.

        Args:
            key: Unique identifier for the rate limit bucket (e.g., API key hash).
            limit: Maximum number of requests allowed in the window.
            window: Time window in seconds.

        Returns:
            Tuple of (allowed, remaining, limit, reset_time).
            - allowed: True if the request is within the limit.
            - remaining: Number of remaining requests in the current window.
            - limit: The rate limit cap.
            - reset_time: Unix timestamp when the window resets.
        """
        redis_client = await self._get_redis()

        bucket_key = f"rate_limit:{key}"
        now = await redis_client.time()
        current_time = int(now[0])
        window_start = current_time - (current_time % window)
        reset_time = window_start + window

        # Use a pipeline for atomic operations
        pipe = redis_client.pipeline()

        # Increment the counter for this window
        pipe.hincrby(bucket_key, str(window_start), 1)
        # Set expiry on the hash to auto-cleanup old windows
        pipe.expire(bucket_key, window * 2)

        results = await pipe.execute()
        current_count = results[0]

        remaining = max(0, limit - current_count)
        allowed = current_count <= limit

        return allowed, remaining, limit, reset_time

    async def close(self) -> None:
        """Close the Redis connection."""
        if self._redis is not None:
            await self._redis.close()
            self._redis = None


# Global rate limiter instance
rate_limiter = RateLimiter()
