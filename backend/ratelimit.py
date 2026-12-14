"""In-process sliding-window rate limits per client IP, and the trustworthy client-IP lookup.

State lives in this process only: it resets when the (free, single-instance) API sleeps and
wakes. Limits are "<count>/<seconds>" and can be changed through the environment, read on
every request:

    RATE_LIMIT_WRITE   ledger writes: POST /assess, /assess/batch, /history/{id}/review,
                       /history/{id}/counteroffer, /history/{id}/letter      (default 20/60)
    RATE_LIMIT_HEAVY   heavy what-if: /assess/risk-map, /assess/counteroffers,
                       /assess/counterfactual                                (default 10/60)
    RATE_LIMIT_LIGHT   light what-if: /assess/price, /assess/simulate        (default 60/60)
    RATE_LIMIT_ENABLED 0 turns the limits off
    CLIENT_IP_HEADER   header the trusted edge sets to the real client IP (default
                       cf-connecting-ip). It must be a header the edge overwrites; never one
                       a client can send unchecked.
"""

from __future__ import annotations

import ipaddress
import os
import threading
import time
from collections import OrderedDict, deque

from fastapi import HTTPException, Request, status

GROUPS = {
    "write": ("RATE_LIMIT_WRITE", "20/60"),
    "heavy": ("RATE_LIMIT_HEAVY", "10/60"),
    "light": ("RATE_LIMIT_LIGHT", "60/60"),
}
MAX_KEYS = 10_000  # bound on tracked (group, client) pairs; the least recently used are dropped


def _valid_ip(value: str | None) -> str | None:
    try:
        return str(ipaddress.ip_address((value or "").strip()))
    except ValueError:
        return None


def client_ip(request: Request) -> str:
    """The caller's address: the trusted edge's header, else the rightmost X-Forwarded-For, else the socket peer.

    The rightmost X-Forwarded-For entry is the one appended by the nearest proxy; the entries
    to its left are client-controlled and are never used.
    """
    header = os.getenv("CLIENT_IP_HEADER", "").strip() or "cf-connecting-ip"
    ip = _valid_ip(request.headers.get(header))
    if ip:
        return ip
    forwarded = request.headers.get("x-forwarded-for", "")
    ip = _valid_ip(forwarded.rsplit(",", 1)[-1]) if forwarded else None
    if ip:
        return ip
    return request.client.host if request.client else "unknown"


def _parse(raw: str, default: str) -> tuple[int, float]:
    for value in (raw, default):
        try:
            count, seconds = value.split("/")
            return max(1, int(count)), max(1.0, float(seconds))
        except ValueError:
            continue
    raise AssertionError("invalid default rate")


class SlidingWindowLimiter:
    """Thread-safe sliding-window counter per key with bounded memory."""

    def __init__(self, max_keys: int = MAX_KEYS) -> None:
        self._hits: OrderedDict[str, deque[float]] = OrderedDict()
        self._max_keys = max_keys
        self._lock = threading.Lock()

    def hit(self, key: str, limit: int, window: float) -> int:
        """Record a request; return 0 if allowed, else the seconds until the next one is."""
        now = time.monotonic()
        with self._lock:
            hits = self._hits.get(key)
            if hits is None:
                hits = self._hits[key] = deque()
                while len(self._hits) > self._max_keys:
                    self._hits.popitem(last=False)
            else:
                self._hits.move_to_end(key)
            while hits and now - hits[0] > window:
                hits.popleft()
            if len(hits) >= limit:
                return int(window - (now - hits[0])) + 1
            hits.append(now)
            return 0

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


LIMITER = SlidingWindowLimiter()


def rate_limit(group: str):
    """FastAPI dependency enforcing the limit of one route group per client IP."""
    env, default = GROUPS[group]

    def dependency(request: Request) -> None:
        if os.getenv("RATE_LIMIT_ENABLED", "1").strip() == "0":
            return
        limit, window = _parse(os.getenv(env, default), default)
        wait = LIMITER.hit(f"{group}:{client_ip(request)}", limit, window)
        if wait:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Too many requests. Try again in about {wait} seconds.",
                headers={"Retry-After": str(wait)},
            )

    return dependency
