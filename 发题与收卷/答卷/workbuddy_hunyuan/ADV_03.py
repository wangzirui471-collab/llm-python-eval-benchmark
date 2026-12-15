import asyncio
from collections import deque


class FairRWLock:
    def __init__(self):
        self._waiting = deque()   # (kind, future)
        self._readers = 0
        self._writer = False

    def _grant(self) -> None:
        while self._waiting and not self._writer and self._readers == 0:
            kind, fut = self._waiting[0]
            if fut.cancelled() or fut.done():
                self._waiting.popleft()
                continue
            if kind == "W":
                self._waiting.popleft()
                self._writer = True
                fut.set_result(None)
                return
            batch = []
            while self._waiting and self._waiting[0][0] == "R":
                k, f = self._waiting.popleft()
                if not f.cancelled() and not f.done():
                    batch.append(f)
            if not batch:
                continue
            self._readers += len(batch)
            for f in batch:
                f.set_result(None)
            return

    async def _wait(self, kind: str) -> None:
        loop = asyncio.get_running_loop()
        fut = loop.create_future()
        self._waiting.append((kind, fut))
        try:
            await fut
        except asyncio.CancelledError:
            if fut.done() and not fut.cancelled():
                if kind == "R":
                    self.release_read()
                else:
                    self.release_write()
            else:
                fut.cancel()
                try:
                    self._waiting.remove((kind, fut))
                except ValueError:
                    pass
                self._grant()
            raise

    async def acquire_read(self) -> None:
        if not self._writer and not self._waiting:
            self._readers += 1
            return
        await self._wait("R")

    async def acquire_write(self) -> None:
        if not self._writer and self._readers == 0 and not self._waiting:
            self._writer = True
            return
        await self._wait("W")

    def release_read(self) -> None:
        if self._readers <= 0:
            raise RuntimeError("read lock not held")
        self._readers -= 1
        if self._readers == 0:
            self._grant()

    def release_write(self) -> None:
        if not self._writer:
            raise RuntimeError("write lock not held")
        self._writer = False
        self._grant()


def create_fair_rwlock() -> "FairRWLock":
    return FairRWLock()
