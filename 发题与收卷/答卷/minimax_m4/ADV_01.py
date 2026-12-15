import asyncio
from typing import Awaitable, Callable


async def run_singleflight_batch(
    requests: list[str],
    loader: Callable[[str], Awaitable[object]],
    max_inflight: int = 8,
) -> list[dict]:
    if max_inflight <= 0:
        raise ValueError("max_inflight 必须为正整数")
    if not requests:
        return []

    sem = asyncio.Semaphore(max_inflight)

    order: list[str] = []
    index_of: dict[str, int] = {}
    for k in requests:
        if k not in index_of:
            index_of[k] = len(order)
            order.append(k)

    results: list = [None] * len(order)

    async def run(key: str, idx: int) -> None:
        async with sem:
            try:
                value = await loader(key)
            except Exception as exc:
                results[idx] = {"key": key, "ok": False, "error": type(exc).__name__}
            else:
                results[idx] = {"key": key, "ok": True, "value": value}

    tasks = [asyncio.ensure_future(run(k, i)) for i, k in enumerate(order)]
    await asyncio.gather(*tasks)

    return [results[index_of[k]] for k in requests]
