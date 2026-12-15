import asyncio


class FairRWLock:
    def __init__(self):
        self._readers = 0
        self._writer = False
        self._queue = []

    def _remove(self, entry):
        for i, e in enumerate(self._queue):
            if e is entry:
                del self._queue[i]
                return

    def _wake(self):
        while self._queue:
            head = self._queue[0]
            if head[0] == "w":
                if self._readers > 0 or self._writer:
                    return
                self._queue.pop(0)
                self._writer = True
                head[2] = True
                if not head[1].done():
                    head[1].set_result(None)
                return
            if self._writer:
                return
            self._queue.pop(0)
            self._readers += 1
            head[2] = True
            if not head[1].done():
                head[1].set_result(None)

    async def acquire_read(self) -> None:
        if not self._writer and not self._queue:
            self._readers += 1
            return
        loop = asyncio.get_running_loop()
        fut = loop.create_future()
        entry = ["r", fut, False]
        self._queue.append(entry)
        try:
            await fut
        except asyncio.CancelledError:
            if entry[2]:
                self._readers -= 1
            else:
                self._remove(entry)
            self._wake()
            raise

    async def acquire_write(self) -> None:
        if not self._writer and self._readers == 0 and not self._queue:
            self._writer = True
            return
        loop = asyncio.get_running_loop()
        fut = loop.create_future()
        entry = ["w", fut, False]
        self._queue.append(entry)
        try:
            await fut
        except asyncio.CancelledError:
            if entry[2]:
                self._writer = False
            else:
                self._remove(entry)
            self._wake()
            raise

    def release_read(self) -> None:
        if self._readers <= 0:
            raise RuntimeError("未持有读锁，无法释放")
        self._readers -= 1
        self._wake()

    def release_write(self) -> None:
        if not self._writer:
            raise RuntimeError("未持有写锁，无法释放")
        self._writer = False
        self._wake()


def create_fair_rwlock() -> "FairRWLock":
    return FairRWLock()
