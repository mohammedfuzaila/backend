"""In-memory 60-second TTL cache for /api/portfolio/ bootstrap responses."""

import threading
from typing import Any

from cachetools import TTLCache

_lock = threading.Lock()
_portfolio_cache: TTLCache[str, Any] = TTLCache(maxsize=32, ttl=60)


def get_portfolio_cache(key: str) -> Any | None:
    """Fetch cached portfolio bootstrap payload or None."""
    with _lock:
        return _portfolio_cache.get(key)


def set_portfolio_cache(key: str, payload: Any) -> None:
    """Store portfolio bootstrap payload with 60s TTL."""
    with _lock:
        _portfolio_cache[key] = payload


def clear_portfolio_cache() -> None:
    """Invalidate all cached portfolio bootstrap variants after any write."""
    with _lock:
        _portfolio_cache.clear()
