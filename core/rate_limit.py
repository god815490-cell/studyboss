"""Sliding-window in-memory rate limiter dùng cho auth, AI và upload endpoints."""

import collections
import threading
import time
from typing import Callable, Deque, Dict, Optional


class SimpleRateLimiter:
    """Rate limiter theo cửa sổ trượt (thread-safe, tự dọn key cũ tránh rò rỉ RAM)."""

    def __init__(
        self,
        max_requests: int = 15,
        window_seconds: int = 60,
        clock: Optional[Callable[[], float]] = None,
        cleanup_threshold: int = 500,
    ):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._clock = clock or time.monotonic
        self._cleanup_threshold = cleanup_threshold
        self._lock = threading.Lock()
        self._hits: Dict[str, Deque[float]] = collections.defaultdict(collections.deque)

    def check(self, key: str) -> bool:
        now = self._clock()
        with self._lock:
            if len(self._hits) > self._cleanup_threshold:
                stale_keys = [
                    k for k, d in self._hits.items()
                    if not d or (now - d[-1]) > self.window_seconds
                ]
                for sk in stale_keys:
                    del self._hits[sk]

            dq = self._hits[key]
            while dq and (now - dq[0]) > self.window_seconds:
                dq.popleft()
            if len(dq) >= self.max_requests:
                return False
            dq.append(now)
            return True

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()
