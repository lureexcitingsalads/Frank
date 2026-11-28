"""Parallel map with a cap on work in flight.

multiprocessing's Pool.imap keeps accepting results even when the consumer
(writing to SQLite) falls behind, so on a 6-million-article Wikipedia the
backlog can grow until the PC runs out of memory. This keeps at most
``max_inflight`` items between "read from the dump" and "written to the pack".
"""

from __future__ import annotations

import threading


def bounded_imap(pool, func, iterable, chunksize: int = 64, max_inflight: int | None = None):
    workers = getattr(pool, "_processes", 4) or 4
    # Must comfortably exceed one chunk, or the feeder could wait on a chunk it is still filling.
    max_inflight = max(max_inflight or workers * chunksize * 4, chunksize * 3)
    slots = threading.Semaphore(max_inflight)

    def feed():
        for item in iterable:
            slots.acquire()
            yield item

    for result in pool.imap(func, feed(), chunksize=chunksize):
        slots.release()
        yield result
