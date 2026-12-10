"""Per-IP rate limiting and active-concurrency guards."""

from __future__ import annotations

import asyncio
from collections import defaultdict

from slowapi import Limiter
from slowapi.util import get_remote_address


def create_rate_limiter(default_limit: str) -> Limiter:
    """Create a slowapi Limiter keyed by client IP address."""
    return Limiter(
        key_func=get_remote_address,
        default_limits=[default_limit],
        headers_enabled=False,
    )


class ConcurrencyLimiter:
    """Enforces at most max_concurrent active runs per client IP."""

    def __init__(self, max_concurrent_per_ip: int = 1) -> None:
        self._max = max_concurrent_per_ip
        self._active: dict[str, int] = defaultdict(int)
        self._lock = asyncio.Lock()

    async def acquire(self, client_ip: str) -> bool:
        """Try to acquire an active run slot for client_ip."""
        async with self._lock:
            if self._active[client_ip] >= self._max:
                return False
            self._active[client_ip] += 1
            return True

    async def release(self, client_ip: str) -> None:
        """Release an active run slot for client_ip."""
        async with self._lock:
            current = self._active.get(client_ip, 0)
            if current <= 1:
                self._active.pop(client_ip, None)
            else:
                self._active[client_ip] = current - 1

    def active_count(self, client_ip: str) -> int:
        """Return current active runs for client_ip."""
        return self._active.get(client_ip, 0)
