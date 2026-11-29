# AttendSure Backend - Common Response Cache & Single-Flight Helpers
# File: D:\AttendSure_V3\backend\common\cache_utils.py

import hashlib
import sys
import threading
from typing import Callable, TypeVar

from django.core.cache import cache

T = TypeVar("T")

_VERSION_LOCK = threading.Lock()
_LOCK_STRIPES = [threading.Lock() for _ in range(256)]


def is_response_cache_enabled() -> bool:
    """Skip short-TTL response caching during manage.py test runs that mutate ORM rows directly."""
    return "test" not in sys.argv


def _version_cache_key(namespace: str) -> str:
    return f"attendsure:ver:{namespace}"


def get_cache_version(namespace: str) -> int:
    if not is_response_cache_enabled():
        return 0
    val = cache.get(_version_cache_key(namespace))
    if isinstance(val, int) and val > 0:
        return val
    cache.set(_version_cache_key(namespace), 1, timeout=None)
    return 1


def bump_cache_version(*namespaces: str) -> None:
    """Instantly invalidates versioned read caches across one or more namespaces."""
    if not namespaces:
        return
    with _VERSION_LOCK:
        for ns in namespaces:
            if not ns:
                continue
            key = _version_cache_key(ns)
            current = cache.get(key)
            next_val = (current + 1) if isinstance(current, int) and current > 0 else 2
            cache.set(key, next_val, timeout=None)


def request_cache_host(request) -> str:
    """Separates cached absolute media URLs by scheme and host (LAN vs HTTPS tunnel)."""
    if not request:
        return "none"
    try:
        scheme = "https" if request.is_secure() else "http"
        host = str(request.get_host() or "none")
        return f"{scheme}:{host}"
    except Exception:
        return "none"


def _stripe_for_key(cache_key: str) -> threading.Lock:
    digest = hashlib.blake2b(cache_key.encode("utf-8"), digest_size=2).digest()
    return _LOCK_STRIPES[int.from_bytes(digest, "big") % len(_LOCK_STRIPES)]


def get_or_compute_cached(
    cache_key: str,
    compute_fn: Callable[[], T],
    *,
    timeout: int = 15,
    bypass: bool = False,
) -> T:
    """
    Thread-safe single-flight cache lookup.
    Prevents concurrent duplicate polling requests from stampeding PostgreSQL or the Python GIL.
    """
    if not is_response_cache_enabled():
        return compute_fn()

    if not bypass:
        hit = cache.get(cache_key)
        if hit is not None:
            return hit

    lock = _stripe_for_key(cache_key)
    with lock:
        if not bypass:
            hit = cache.get(cache_key)
            if hit is not None:
                return hit
        value = compute_fn()
        cache.set(cache_key, value, timeout=timeout)
        return value
