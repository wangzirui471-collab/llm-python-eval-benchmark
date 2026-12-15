import asyncio
from collections import deque


class FairRWLock:
    def __init__(self):
        self.active_readers = 0
        self.active_writer = False
        self.queue = deque()

    def _process_queue(self):
        if self.active_writer or self.active_readers > 0:
            return
        while self.queue and self.queue[0]["state"] == "cancelled":
            self.queue.popleft()
        if not self.queue:
            return
        if self.queue[0]["kind"] == "write":
            waiter = self.queue.popleft()
            waiter["state"] = "granted"
            self.active_writer = True
            if not waiter["future"].done():
                waiter["future"].set_result(None)
            return
        while self.queue and self.queue[0]["kind"] == "read":
            waiter = self.queue.popleft()
            if waiter["state"] == "cancelled":
                continue
            waiter["state"] = "granted"
            self.active_readers += 1
            if not waiter["future"].done():
                waiter["future"].set_result(None)

    async def _acquire(self, kind):
        if kind == "read":
            immediate = not self.active_writer and not self.queue
        else:
            immediate = not self.active_writer and self.active_readers == 0 and not self.queue
        if immediate:
            if kind == "read":
                self.active_readers += 1
            else:
                self.active_writer = True
            return
        future = asyncio.get_running_loop().create_future()
        waiter = {"kind": kind, "future": future, "state": "waiting"}
        self.queue.append(waiter)
        try:
            await future
        except asyncio.CancelledError:
            if waiter["state"] == "waiting":
                waiter["state"] = "cancelled"
                try:
                    self.queue.remove(waiter)
                except ValueError:
                    pass
                self._process_queue()
            elif waiter["state"] == "granted":
                waiter["state"] = "cancelled"
                if kind == "read":
                    self.active_readers -= 1
                else:
                    self.active_writer = False
                self._process_queue()
            raise

    async def acquire_read(self):
        await self._acquire("read")

    async def acquire_write(self):
        await self._acquire("write")

    def release_read(self):
        if self.active_readers <= 0:
            raise RuntimeError("read lock is not held")
        self.active_readers -= 1
        if self.active_readers == 0:
            self._process_queue()

    def release_write(self):
        if not self.active_writer:
            raise RuntimeError("write lock is not held")
        self.active_writer = False
        self._process_queue()


def create_fair_rwlock() -> "FairRWLock":
    return FairRWLock()
