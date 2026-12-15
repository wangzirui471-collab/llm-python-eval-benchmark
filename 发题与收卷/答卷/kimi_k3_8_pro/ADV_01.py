import asyncio
from typing import Awaitable, Callable


async def run_singleflight_batch(requests: list[str], loader: Callable[[str], Awaitable[object]], max_inflight: int = 8) -> list[dict]:
    if max_inflight <= 0:
        raise ValueError("max_inflight must be positive")
    if not requests:
        return []
    unique_keys = list(dict.fromkeys(requests))
    semaphore = asyncio.Semaphore(max_inflight)

    async def load_one(key):
        async with semaphore:
            try:
                value = await loader(key)
                return {"key": key, "ok": True, "value": value}
            except Exception as exc:
                return {"key": key, "ok": False, "error": type(exc).__name__}

    loaded = await asyncio.gather(*(load_one(key) for key in unique_keys))
    results = dict(zip(unique_keys, loaded))
    return [dict(results[key], key=key) for key in requests]
