import asyncio
from collections import deque


class FairRWLock:
    def __init__(self):
        self._readers = 0
        self._writer = False
        # queue items: (kind, future) where kind in {"R", "W"}
        self._queue = deque()
        self._read_owner = {}   # asyncio task -> bool (read held)
        self._write_owner = {}  # asyncio task -> bool

    def _has_writer_waiting(self):
        return any(k == "W" for k, _ in self._queue)

    def _grant_waiters(self):
        """Grant queued waiters in FIFO order. No await points in here."""
        if self._writer:
            return
        while self._queue:
            kind, fut = self._queue[0]
            if kind == "W":
                # Writer must wait for all active readers to drain.
                if self._readers == 0:
                    self._queue.popleft()
                    self._writer = True
                    if not fut.done():
                        fut.set_result(None)
                return
            # Head is a reader: grant the consecutive leading batch of readers
            # (up to the next writer). Readers already queued ahead of a writer
            # are never starved; new readers arriving after a writer always
            # enqueue behind it via acquire_read's fast-path check.
            while self._queue and self._queue[0][0] == "R":
                _, rfut = self._queue.popleft()
                self._readers += 1
                if not rfut.done():
                    rfut.set_result(None)
            # If the next head is a writer, it can only proceed once readers
            # drain (handled on release_read).
            if self._queue and self._queue[0][0] == "W":
                return

    async def _wait_enqueue(self, kind):
        loop = asyncio.get_event_loop()
        fut = loop.create_future()
        item = (kind, fut)
        self._queue.append(item)
        self._grant_waiters()
        granted = False
        try:
            await fut
            granted = True
            return item
        except asyncio.CancelledError:
            # If already granted but cancellation arrived before resumption,
            # return the lock/count instead of leaking it.
            if granted or fut.done():
                if kind == "R":
                    self._readers = max(0, self._readers - 1)
                else:
                    self._writer = False
            else:
                try:
                    self._queue.remove(item)
                except ValueError:
                    pass
            self._grant_waiters()
            raise

    async def acquire_read(self):
        task = asyncio.current_task()
        if task in self._read_owner or task in self._write_owner:
            raise RuntimeError("lock already held by this task")
        # Fast path: no writer active/waiting and queue empty.
        if not self._writer and not self._has_writer_waiting() and not self._queue:
            self._readers += 1
            self._read_owner[task] = True
            return
        await self._wait_enqueue("R")
        # Granted: record ownership. (If cancelled right after grant, we still
        # reach here or the runtime raises before; handled below.)
        self._read_owner[task] = True

    async def acquire_write(self):
        task = asyncio.current_task()
        if task in self._write_owner or task in self._read_owner:
            raise RuntimeError("lock already held by this task")
        if not self._writer and self._readers == 0 and not self._queue:
            self._writer = True
            self._write_owner[task] = True
            return
        await self._wait_enqueue("W")
        self._write_owner[task] = True

    def release_read(self):
        task = asyncio.current_task()
        if not self._read_owner.pop(task, False):
            raise RuntimeError("read lock not held by this task")
        if self._readers <= 0:
            raise RuntimeError("read count corrupted")
        self._readers -= 1
        self._grant_waiters()

    def release_write(self):
        task = asyncio.current_task()
        if not self._write_owner.pop(task, False):
            raise RuntimeError("write lock not held by this task")
        self._writer = False
        self._grant_waiters()


def create_fair_rwlock() -> "FairRWLock":
    return FairRWLock()
