import threading
import time
from collections import deque

from fastapi import HTTPException, Request, status


class SlidingWindowRateLimiter:
    """Thread-safe in-memory per-IP sliding-window rate limiter.

    Note: Effective per worker process. If scaling to multiple workers/instances
    on Render, back this with a shared store such as Redis.
    """

    def __init__(self, max_requests: int, window_seconds: int) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def _get_client_ip(self, request: Request) -> str:
        forwarded_for = request.headers.get("x-forwarded-for")
        if forwarded_for:
            return forwarded_for.split(",")[0].strip()
        if request.client and request.client.host:
            return request.client.host
        return "unknown"

    def __call__(self, request: Request) -> None:
        client_ip = self._get_client_ip(request)
        now = time.monotonic()
        cutoff = now - self.window_seconds

        with self._lock:
            timestamps = self._hits.get(client_ip)
            if timestamps is None:
                timestamps = deque()
                self._hits[client_ip] = timestamps

            while timestamps and timestamps[0] <= cutoff:
                timestamps.popleft()

            if len(timestamps) >= self.max_requests:
                retry_after = max(1, int(self.window_seconds - (now - timestamps[0])))
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Too many requests. Please try again later.",
                    headers={"Retry-After": str(retry_after)},
                )

            timestamps.append(now)

            # Periodically prune stale keys to keep memory bounded
            if len(self._hits) > 1000:
                stale_keys = [
                    key for key, dq in self._hits.items() if not dq or dq[-1] <= cutoff
                ]
                for key in stale_keys:
                    del self._hits[key]
