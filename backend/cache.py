"""Simple in-memory cache with TTL"""
from datetime import datetime, timedelta
from threading import Lock

_cache = {}
_lock = Lock()

def get(key):
    with _lock:
        if key in _cache:
            value, expiry = _cache[key]
            if datetime.now() < expiry:
                return value
            del _cache[key]
    return None

def set(key, value, ttl_seconds=60):
    with _lock:
        _cache[key] = (value, datetime.now() + timedelta(seconds=ttl_seconds))

def clear():
    with _lock:
        _cache.clear()
