"""Rate limiting utilities: slowapi Limiter plus failed-login sliding window tracker."""

import threading
import time
from collections import defaultdict, deque

from fastapi import Request
from slowapi import Limiter


def get_client_ip(request: Request) -> str:
    """Resolve client IP honoring X-Forwarded-For behind Render proxy."""
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        first = forwarded.split(",")[0].strip()
        if first:
            return first
    if request.client and request.client.host:
        return request.client.host
    return "127.0.0.1"


limiter = Limiter(key_func=get_client_ip)


class FailedLoginLimiter:
    """Track failed login attempts per IP and per username (5 per 15 minutes)."""

    def __init__(self, max_attempts: int = 5, window_seconds: int = 900) -> None:
        self.max_attempts = max_attempts
        self.window_seconds = window_seconds
        self._lock = threading.Lock()
        self._by_ip: dict[str, deque[float]] = defaultdict(deque)
        self._by_user: dict[str, deque[float]] = defaultdict(deque)

    def _prune(self, bucket: deque[float], now: float) -> None:
        cutoff = now - self.window_seconds
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()

    def is_blocked(self, ip: str, username: str) -> bool:
        """Return True if either client IP or username exceeded failed attempt threshold."""
        now = time.monotonic()
        norm_user = username.strip().lower()
        with self._lock:
            ip_q = self._by_ip[ip]
            self._prune(ip_q, now)
            if len(ip_q) >= self.max_attempts:
                return True
            if norm_user:
                user_q = self._by_user[norm_user]
                self._prune(user_q, now)
                if len(user_q) >= self.max_attempts:
                    return True
        return False

    def record_failure(self, ip: str, username: str) -> None:
        """Record a failed login timestamp against both IP and username."""
        now = time.monotonic()
        norm_user = username.strip().lower()
        with self._lock:
            self._prune(self._by_ip[ip], now)
            self._by_ip[ip].append(now)
            if norm_user:
                self._prune(self._by_user[norm_user], now)
                self._by_user[norm_user].append(now)

    def reset(self) -> None:
        """Clear all recorded failed attempts (used between tests)."""
        with self._lock:
            self._by_ip.clear()
            self._by_user.clear()


failed_login_limiter = FailedLoginLimiter(max_attempts=5, window_seconds=900)
