import asyncio
from typing import Awaitable, Callable


async def run_singleflight_batch(
    requests: list[str],
    loader: Callable[[str], Awaitable[object]],
    max_inflight: int = 8,
) -> list[dict]:
    if max_inflight <= 0:
        raise ValueError("max_inflight must be positive")
    if not requests:
        return []
    sem = asyncio.Semaphore(max_inflight)
    keys = list(dict.fromkeys(requests))

    async def one(key: str):
        async with sem:
            return await loader(key)

    tasks = [asyncio.create_task(one(k)) for k in keys]
    try:
        outs = await asyncio.gather(*tasks, return_exceptions=True)
    except BaseException:
        for t in tasks:
            t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        raise
    mapping = {}
    for k, o in zip(keys, outs):
        if isinstance(o, BaseException):
            mapping[k] = {"key": k, "ok": False, "error": type(o).__name__}
        else:
            mapping[k] = {"key": k, "ok": True, "value": o}
    return [dict(mapping[k]) for k in requests]
