import asyncio
from collections import deque
from concurrent.futures import ThreadPoolExecutor
import heapq
import re
import socket
import struct
import threading
import weakref


def create_fair_rwlock():
    class Waiter:
        def __init__(self, kind):
            self.kind = kind
            self.future = asyncio.get_running_loop().create_future()
            self.granted = False

    class FairRWLock:
        def __init__(self):
            self.readers = 0
            self.writer = False
            self.waiters = deque()

        def _dispatch(self):
            if self.writer:
                return
            if self.readers == 0 and self.waiters and self.waiters[0].kind == "write":
                waiter = self.waiters.popleft()
                self.writer = True
                waiter.granted = True
                if not waiter.future.done():
                    waiter.future.set_result(None)
                return
            if self.readers == 0:
                while self.waiters and self.waiters[0].kind == "read":
                    waiter = self.waiters.popleft()
                    self.readers += 1
                    waiter.granted = True
                    if not waiter.future.done():
                        waiter.future.set_result(None)

        async def acquire_read(self):
            if not self.writer and not self.waiters:
                self.readers += 1
                return
            waiter = Waiter("read")
            self.waiters.append(waiter)
            self._dispatch()
            try:
                await waiter.future
            except asyncio.CancelledError:
                if waiter.granted:
                    self.release_read()
                else:
                    try:
                        self.waiters.remove(waiter)
                    except ValueError:
                        pass
                    self._dispatch()
                raise

        async def acquire_write(self):
            if not self.writer and self.readers == 0 and not self.waiters:
                self.writer = True
                return
            waiter = Waiter("write")
            self.waiters.append(waiter)
            self._dispatch()
            try:
                await waiter.future
            except asyncio.CancelledError:
                if waiter.granted:
                    self.release_write()
                else:
                    try:
                        self.waiters.remove(waiter)
                    except ValueError:
                        pass
                    self._dispatch()
                raise

        def release_read(self):
            if self.readers <= 0:
                raise RuntimeError("read lock not held")
            self.readers -= 1
            if self.readers == 0:
                self._dispatch()

        def release_write(self):
            if not self.writer:
                raise RuntimeError("write lock not held")
            self.writer = False
            self._dispatch()

    return FairRWLock()
