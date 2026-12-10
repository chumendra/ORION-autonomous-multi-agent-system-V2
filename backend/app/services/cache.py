"""In-memory TTL + LRU cache for search and URL fetch results."""

from __future__ import annotations

import time
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any


@dataclass
class CacheEntry:
    """Cached value paired with its expiration timestamp."""

    value: Any
    expires_at: float


class TTLCache:
    """Bounded LRU cache with per-entry time-to-live expiration."""

    def __init__(
        self,
        ttl_seconds: float = 900.0,
        max_size: int = 256,
        clock: Callable[[], float] | None = None,
    ) -> None:
        if ttl_seconds <= 0:
            raise ValueError("ttl_seconds must be positive.")
        if max_size <= 0:
            raise ValueError("max_size must be positive.")
        self._ttl = ttl_seconds
        self._max_size = max_size
        self._clock = clock or time.monotonic
        self._store: OrderedDict[str, CacheEntry] = OrderedDict()
        self.hits = 0
        self.misses = 0

    def get(self, key: str) -> tuple[bool, Any]:
        """Retrieve a value if present and unexpired; returns (hit, value)."""
        entry = self._store.get(key)
        if entry is None:
            self.misses += 1
            return False, None
        if self._clock() >= entry.expires_at:
            self._store.pop(key, None)
            self.misses += 1
            return False, None
        self._store.move_to_end(key)
        self.hits += 1
        return True, entry.value

    def set(self, key: str, value: Any) -> None:
        """Store a value under key, evicting least-recently-used if full."""
        expires_at = self._clock() + self._ttl
        if key in self._store:
            self._store.move_to_end(key)
        self._store[key] = CacheEntry(value=value, expires_at=expires_at)
        while len(self._store) > self._max_size:
            self._store.popitem(last=False)

    def clear(self) -> None:
        """Remove all entries and reset hit/miss counters."""
        self._store.clear()
        self.hits = 0
        self.misses = 0

    def stats(self) -> dict[str, int]:
        """Return cache telemetry counters."""
        return {"hits": self.hits, "misses": self.misses, "size": len(self._store)}
