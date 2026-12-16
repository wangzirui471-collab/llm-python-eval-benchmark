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
    tasks: dict[str, asyncio.Task] = {}

    async def _fetch(key: str) -> dict:
        async with sem:
            try:
                val = await loader(key)
                return {"key": key, "ok": True, "value": val}
            except Exception as exc:
                return {"key": key, "ok": False, "error": type(exc).__name__}

    for k in requests:
        if k not in tasks:
            tasks[k] = asyncio.create_task(_fetch(k))

    resolved = await asyncio.gather(*tasks.values())
    res_map = {item["key"]: item for item in resolved}
    return [dict(res_map[k]) for k in requests]
