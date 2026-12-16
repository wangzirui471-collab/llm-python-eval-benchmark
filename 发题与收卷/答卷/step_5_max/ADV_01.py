import asyncio
from collections import deque
from concurrent.futures import ThreadPoolExecutor
import heapq
import re
import socket
import struct
import threading
import weakref


async def run_singleflight_batch(requests: list[str], loader, max_inflight: int = 8) -> list[dict]:
    if max_inflight <= 0:
        raise ValueError("max_inflight must be positive")
    if not requests:
        return []
    keys = list(dict.fromkeys(requests))
    semaphore = asyncio.Semaphore(max_inflight)

    async def load(key):
        async with semaphore:
            try:
                return True, await loader(key)
            except Exception as exc:
                return False, type(exc).__name__

    values = await asyncio.gather(*(load(key) for key in keys))
    by_key = dict(zip(keys, values))
    output = []
    for key in requests:
        ok, value = by_key[key]
        output.append({"key": key, "ok": True, "value": value} if ok
                      else {"key": key, "ok": False, "error": value})
    return output
