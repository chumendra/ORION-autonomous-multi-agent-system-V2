"""Unit tests for TTL + LRU cache."""

from __future__ import annotations

from app.services.cache import TTLCache


def test_cache_ttl_expiry() -> None:
    """Entries expire after ttl_seconds and record misses."""
    now = [100.0]
    cache = TTLCache(ttl_seconds=10.0, max_size=4, clock=lambda: now[0])
    cache.set("k1", {"v": 1})

    hit, val = cache.get("k1")
    assert hit is True and val == {"v": 1}

    now[0] = 111.0
    hit_expired, val_expired = cache.get("k1")
    assert hit_expired is False and val_expired is None
    assert cache.hits == 1 and cache.misses == 1


def test_cache_lru_eviction() -> None:
    """Least recently used entry is evicted when capacity is reached."""
    cache = TTLCache(ttl_seconds=60.0, max_size=2, clock=lambda: 0.0)
    cache.set("a", 1)
    cache.set("b", 2)
    assert cache.get("a")[0] is True  # 'a' becomes MRU; 'b' is LRU
    cache.set("c", 3)
    assert cache.get("b")[0] is False
    assert cache.get("a")[0] is True
    assert cache.get("c")[0] is True
