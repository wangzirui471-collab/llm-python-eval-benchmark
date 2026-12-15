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

    async def one(key: str):
        async with sem:
            return await loader(key)

    # One task per unique key (single-flight), created in first-appearance order.
    for key in requests:
        if key not in tasks:
            tasks[key] = asyncio.ensure_future(one(key))

    # Await every unique task, capturing result or exception without retry.
    outcomes: dict[str, dict] = {}
    for key, task in tasks.items():
        try:
            value = await task
            outcomes[key] = {"key": key, "ok": True, "value": value}
        except Exception as exc:  # noqa: BLE001 - propagate as error record
            outcomes[key] = {"key": key, "ok": False, "error": type(exc).__name__}

    return [dict(outcomes[key]) for key in requests]
