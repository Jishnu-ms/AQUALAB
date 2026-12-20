"""Bounded, single-station caches. All state changes still commit to the DB."""

from cachetools import TTLCache
from threading import RLock
from contextlib import contextmanager
from collections import Counter

empty_commands = TTLCache(maxsize=128, ttl=15)
routes = TTLCache(maxsize=32, ttl=600)
reports = TTLCache(maxsize=12, ttl=600)
# The chat must answer from the exact report on screen, even during sampling.
# Values are references, not copies of cached reports.
snapshots = TTLCache(maxsize=12, ttl=3600)
locks = RLock()
writing = Counter()


@contextmanager
def writing_sample(sid):
    # Keep an in-flight upload from racing the station's trash transition.
    with locks:
        writing[sid] += 1
    try:
        yield
    finally:
        with locks:
            writing[sid] -= 1
            if not writing[sid]:
                del writing[sid]


def invalidate(sid):
    with locks:
        for k in list(reports):
            if k[0] == sid:
                reports.pop(k, None)


# Avoid paying for a database read on every incoming GPS packet.
known_surveys = TTLCache(maxsize=64, ttl=60)
last_status = TTLCache(maxsize=64, ttl=10)
last_write = TTLCache(maxsize=64, ttl=10)
