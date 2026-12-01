"""Simple in-memory rate limiting for the sign-in and password endpoints.

Each key (an IP address, or an email) may make `limit` attempts per
`window` seconds. Past that the API answers 429 with a Retry-After header.

Honest limits of this approach: counts live in this process's memory, so
they reset when the server restarts and are not shared between several
server processes. That is fine for a single-clinic deployment; a bigger
one would move the counters to Redis.
"""

import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request

from config import settings

_hits: dict[str, deque[float]] = defaultdict(deque)


def check_rate_limit(key: str, limit: int, window: int) -> None:
    now = time.monotonic()
    hits = _hits[key]
    while hits and now - hits[0] > window:
        hits.popleft()

    if len(hits) >= limit:
        retry_after = max(1, int(window - (now - hits[0])))
        raise HTTPException(
            status_code=429,
            detail=f"Too many attempts. Try again in {_human(retry_after)}.",
            headers={"Retry-After": str(retry_after)},
        )

    hits.append(now)

    # Keep memory bounded: forget keys that have gone quiet.
    if len(_hits) > 10_000:
        for k in [k for k, v in _hits.items() if not v or now - v[-1] > window]:
            _hits.pop(k, None)


def too_many_failures(key: str, limit: int, window: int) -> None:
    """Raise 429 if `key` already has `limit` recorded failures. Does not count
    this call, so successful sign-ins never use up the allowance."""
    now = time.monotonic()
    hits = _hits[key]
    while hits and now - hits[0] > window:
        hits.popleft()
    if len(hits) >= limit:
        retry_after = max(1, int(window - (now - hits[0])))
        raise HTTPException(
            status_code=429,
            detail=f"Too many failed attempts. Try again in {_human(retry_after)}.",
            headers={"Retry-After": str(retry_after)},
        )


def record_failure(key: str) -> None:
    _hits[key].append(time.monotonic())


def clear_failures(key: str) -> None:
    _hits.pop(key, None)


def _human(seconds: int) -> str:
    if seconds < 60:
        return f"{seconds} seconds"
    minutes = (seconds + 59) // 60
    return f"{minutes} minute{'s' if minutes != 1 else ''}"


def client_ip(request: Request) -> str:
    """The caller's address. Behind a tunnel (e.g. cloudflared) every request
    arrives from 127.0.0.1, so with TRUST_PROXY_HEADERS=true the address the
    tunnel forwards is used instead. Only switch that on when ALL traffic comes
    through the tunnel, otherwise a caller could fake the header."""
    if settings.trust_proxy_headers:
        forwarded = request.headers.get("cf-connecting-ip") or request.headers.get(
            "x-forwarded-for", ""
        ).split(",")[0].strip()
        if forwarded:
            return forwarded
    return request.client.host if request.client else "unknown"


def rate_limit(name: str, limit: int, window: int):
    """FastAPI dependency: limit an endpoint per client IP.

    Usage: @router.post("/login", dependencies=[Depends(rate_limit("login", 10, 60))])
    """

    def dependency(request: Request) -> None:
        check_rate_limit(f"{name}:ip:{client_ip(request)}", limit, window)

    return dependency
