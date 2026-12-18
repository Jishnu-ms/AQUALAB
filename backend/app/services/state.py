"""Bounded, single-station caches. All state changes still commit to the DB."""

from cachetools import TTLCache
from threading import RLock

empty_commands = TTLCache(maxsize=128, ttl=15)
routes = TTLCache(maxsize=32, ttl=600)
reports = TTLCache(maxsize=12, ttl=600)
locks = RLock()


def invalidate(sid):
    with locks:
        for k in list(reports):
            if k[0] == sid:
                reports.pop(k, None)


# Avoid paying for a database read on every incoming GPS packet.
known_surveys = TTLCache(maxsize=64, ttl=60)
last_status = TTLCache(maxsize=64, ttl=10)
last_write = TTLCache(maxsize=64, ttl=10)
