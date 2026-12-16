import asyncio
from collections import deque


class FairRWLock:
    def __init__(self) -> None:
        self._readers = 0
        self._writer = False
        self._waiters: deque[tuple[str, asyncio.Future]] = deque()

    def _wake_next(self) -> None:
        while self._waiters and self._waiters[0][1].done():
            self._waiters.popleft()
        if not self._waiters or self._writer:
            return
        mode, fut = self._waiters[0]
        if mode == "W":
            if self._readers == 0:
                self._waiters.popleft()
                self._writer = True
                fut.set_result(None)
        else:
            while self._waiters and self._waiters[0][0] == "R":
                _, rfut = self._waiters.popleft()
                if not rfut.done():
                    self._readers += 1
                    rfut.set_result(None)

    async def acquire_read(self) -> None:
        if not self._writer and not self._waiters:
            self._readers += 1
            return
        fut = asyncio.get_running_loop().create_future()
        entry = ("R", fut)
        self._waiters.append(entry)
        try:
            await fut
        except asyncio.CancelledError:
            if fut.done() and not fut.cancelled():
                self.release_read()
            else:
                try:
                    self._waiters.remove(entry)
                except ValueError:
                    pass
                self._wake_next()
            raise

    async def acquire_write(self) -> None:
        if not self._writer and self._readers == 0 and not self._waiters:
            self._writer = True
            return
        fut = asyncio.get_running_loop().create_future()
        entry = ("W", fut)
        self._waiters.append(entry)
        try:
            await fut
        except asyncio.CancelledError:
            if fut.done() and not fut.cancelled():
                self.release_write()
            else:
                try:
                    self._waiters.remove(entry)
                except ValueError:
                    pass
                self._wake_next()
            raise

    def release_read(self) -> None:
        if self._readers <= 0:
            raise RuntimeError("Read lock not held")
        self._readers -= 1
        if self._readers == 0:
            self._wake_next()

    def release_write(self) -> None:
        if not self._writer:
            raise RuntimeError("Write lock not held")
        self._writer = False
        self._wake_next()


def create_fair_rwlock() -> FairRWLock:
    return FairRWLock()
