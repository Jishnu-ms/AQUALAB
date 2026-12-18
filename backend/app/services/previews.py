"""Ephemeral, station-authenticated preview of the most recent frame per survey."""

from collections import OrderedDict
from threading import RLock, Timer
from time import monotonic

LIFETIME = 180
cache = OrderedDict()
lock = RLock()


def expire(sid, revision):
    with lock:
        state = cache.get(sid)
        if state and state[1] == revision:
            cache.pop(sid, None)


def remember(sid, sample_id, revision, data, mime):
    with lock:
        previous = cache.pop(sid, None)
        if previous:
            previous[-1].cancel()
        while len(cache) >= 4:
            _, old = cache.popitem(last=False)
            old[-1].cancel()
        timer = Timer(LIFETIME, expire, (sid, revision))
        timer.daemon = True
        cache[sid] = (sample_id, revision, data, mime, monotonic() + LIFETIME, timer)
        timer.start()


def lookup(sid, sample_id, revision):
    with lock:
        current = cache.get(sid)
        if (
            current
            and current[:2] == (sample_id, revision)
            and current[4] > monotonic()
        ):
            return current[2], current[3], max(0, int(current[4] - monotonic()))
