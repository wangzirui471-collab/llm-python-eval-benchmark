# -*- coding: utf-8 -*-
"""第 4 批前半：深水区对抗性专题 ADV_01 ~ ADV_05（并发 2 + 二进制 2 + 安全 1）。"""

PROBLEMS_ADV_1 = [
    {
        "id": "ADV_01",
        "category": "Adversarial",
        "difficulty": "Hard",
        "title": "异步单飞去重与并发上限",
        "entry_point": "run_singleflight_batch",
        "prompt": r'''请仅使用 Python 3.10+ 标准库实现支持同键去重（single-flight）、全局并发上限与异常传播的异步批量加载函数：
`from typing import Awaitable, Callable`
`async def run_singleflight_batch(requests: list[str], loader: Callable[[str], Awaitable[object]], max_inflight: int = 8) -> list[dict]:`

【规约】
1. `requests` 为请求键列表（可含重复键、任意顺序）；`loader` 为异步可调用对象，`await loader(key)` 返回结果或抛出异常。
2. 结果列表必须与 `requests` 一一对应并保持输入顺序：
   - 成功：`{"key": key, "ok": True, "value": 结果}`；
   - 失败：`{"key": key, "ok": False, "error": 异常类名}`（即 `type(exc).__name__`）。
3. 同一次调用内，同一个 key 无论出现多少次，都只能调用 `loader` 恰好一次，所有该 key 的请求共享同一结果或同一失败信息（即使 loader 抛出异常也不重试）。
4. 并发控制：任意时刻处于执行中的不同 key 的 `loader` 调用数不得超过 `max_inflight`；同一 key 的多个请求共享一次调用，不额外占用并发额度。不同 key 应尽快并发执行，而非串行执行。
5. 参数校验：若 `max_inflight <= 0`，必须在调用任何 `loader` 之前抛出 `ValueError`；`requests` 为空时直接返回 `[]` 且不调用 loader。
6. 不得使用全局缓存跨调用复用结果（每次调用相互独立）；不得遗留未等待的后台任务。
''',
        "buggy_code": "",
        "reference_solution": r'''import asyncio
from typing import Awaitable, Callable


async def run_singleflight_batch(
    requests: list[str],
    loader: Callable[[str], Awaitable[object]],
    max_inflight: int = 8,
) -> list[dict]:
    if max_inflight <= 0:
        raise ValueError("max_inflight must be greater than 0")
    if not requests:
        return []

    unique_keys = list(dict.fromkeys(requests))
    sem = asyncio.Semaphore(max_inflight)
    outcomes: dict[str, tuple[bool, object]] = {}

    async def fetch(key: str) -> None:
        async with sem:
            try:
                value = await loader(key)
            except Exception as exc:
                outcomes[key] = (False, type(exc).__name__)
            else:
                outcomes[key] = (True, value)

    tasks = [asyncio.create_task(fetch(k)) for k in unique_keys]
    try:
        await asyncio.gather(*tasks)
    finally:
        for task in tasks:
            if not task.done():
                task.cancel()

    results: list[dict] = []
    for key in requests:
        ok, payload = outcomes[key]
        if ok:
            results.append({"key": key, "ok": True, "value": payload})
        else:
            results.append({"key": key, "ok": False, "error": payload})
    return results
''',
        "test_code": r'''import asyncio
from collections import Counter


def run_basic_tests(func):
    calls = Counter()
    active = 0
    peak = 0

    async def loader(key):
        nonlocal active, peak
        calls[key] += 1
        active += 1
        peak = max(peak, active)
        await asyncio.sleep(0.01)
        active -= 1
        return key.upper()

    reqs = ["a", "b", "a", "c", "b", "d", "a"]
    out = asyncio.run(func(reqs, loader, max_inflight=2))
    assert [r["key"] for r in out] == reqs
    assert all(r["ok"] is True and r["value"] == r["key"].upper() for r in out)
    assert calls == {"a": 1, "b": 1, "c": 1, "d": 1}
    assert peak == 2


def run_edge_tests(func):
    called = False

    async def forbidden_loader(key):
        nonlocal called
        called = True
        return key

    assert asyncio.run(func([], forbidden_loader, max_inflight=3)) == []
    assert called is False

    for bad in (0, -2):
        try:
            asyncio.run(func(["x"], forbidden_loader, max_inflight=bad))
        except ValueError:
            pass
        else:
            raise AssertionError("max_inflight <= 0 必须抛出 ValueError")
    assert called is False

    calls = Counter()

    async def loader(key):
        calls[key] += 1
        await asyncio.sleep(0.005)
        if key == "bad":
            raise ValueError("boom")
        return {"key": key}

    out = asyncio.run(func(["bad", "good", "bad", "good", "bad"], loader, max_inflight=1))
    assert calls == {"bad": 1, "good": 1}
    assert [r["ok"] for r in out] == [False, True, False, True, False]
    assert all(r["error"] == "ValueError" and r["key"] == "bad" for r in out[0::2])
    assert all(r["value"] == {"key": "good"} and r["key"] == "good" for r in out[1::2])

    out2 = asyncio.run(func(["good"], loader, max_inflight=1))
    assert calls["good"] == 2 and out2[0]["ok"] is True
    assert out2[0]["key"] == "good"

    out3 = asyncio.run(func(["same"] * 6, loader, max_inflight=1))
    assert len(out3) == 6 and all(r["value"] == {"key": "same"} for r in out3)
    assert calls["same"] == 1


def run_perf_test(func):
    import time
    import tracemalloc

    reqs = [f"k{i % 120}" for i in range(3000)]
    calls = Counter()

    async def loader(key):
        calls[key] += 1
        await asyncio.sleep(0)
        return len(key) + int(key[1:])

    t0 = time.perf_counter()
    out = asyncio.run(func(reqs, loader, max_inflight=16))
    dt = time.perf_counter() - t0
    assert len(out) == 3000 and all(r["ok"] is True for r in out)
    assert len(calls) == 120 and all(v == 1 for v in calls.values())
    assert dt < 0.8, f"too slow: {dt:.3f}s"

    tracemalloc.start()
    try:
        out2 = asyncio.run(func(reqs[:600], loader, max_inflight=8))
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert len(out2) == 600 and all(r["ok"] is True for r in out2)
    assert peak < 24 * 1024 * 1024, f"peak memory too high: {peak}"
''',
    },
    {
        "id": "ADV_02",
        "category": "Adversarial",
        "difficulty": "Hard",
        "title": "并发转账原子账本",
        "entry_point": "run_parallel_transfers",
        "prompt": r'''请仅使用 Python 3.10+ 标准库实现线程安全的并发账户转账批处理函数：
`def run_parallel_transfers(accounts: dict[str, int], transfers: list[dict], workers: int = 4) -> dict:`

【规约】
1. `accounts` 为 `账户名 -> 初始余额（int）`；函数不得修改传入的 `accounts` 字典及其数值，需先复制。若 `workers < 1` 抛出 `ValueError`。
2. `transfers` 每项为 `{"id": int, "from": str, "to": str, "amount": int}`。使用最多 `workers` 个工作线程并行处理，每条转账必须且只能被处理一次（即使某条校验失败或余额不足）。
3. 每条转账在原子提交时按以下固定优先级校验，首个命中的原因即为拒绝原因：
   - `from` 或 `to` 不在 `accounts` 中 → `"UNKNOWN_ACCOUNT"`；
   - `amount` 不是 `int`（注意 `bool` 不算有效整数）或 `amount <= 0` → `"INVALID_AMOUNT"`；
   - `from == to` → `"SELF_TRANSFER"`；
   - 提交时 `from` 余额小于 `amount` → `"INSUFFICIENT_FUNDS"`。
4. 并发正确性：余额检查、扣款与入账必须是原子的，严禁出现丢失更新、超额透支或竞态错误；多个线程对同一组账户进行相反方向转账时不得死锁。被拒绝的转账绝不可修改任何余额。
5. 返回 `{"balances": dict[str, int], "succeeded": list[int], "rejected": list[dict]}`：
   - `balances` 为全部账户的最终余额；
   - `succeeded` 为成功转账的 `id` 列表，按 `id` 升序排列；
   - `rejected` 每项为 `{"id": id, "reason": reason}`，按 `id` 升序排列。
''',
        "buggy_code": "",
        "reference_solution": r'''import threading


def run_parallel_transfers(
    accounts: dict[str, int],
    transfers: list[dict],
    workers: int = 4,
) -> dict:
    if workers < 1:
        raise ValueError("workers must be >= 1")

    balances = dict(accounts)
    state_lock = threading.Lock()
    cursor_lock = threading.Lock()
    next_index = 0
    succeeded: list[int] = []
    rejected: list[dict] = []
    total = len(transfers)

    def worker() -> None:
        nonlocal next_index
        while True:
            with cursor_lock:
                if next_index >= total:
                    return
                index = next_index
                next_index += 1
            tr = transfers[index]
            tid = tr["id"]
            src = tr["from"]
            dst = tr["to"]
            amount = tr["amount"]
            with state_lock:
                if src not in balances or dst not in balances:
                    rejected.append({"id": tid, "reason": "UNKNOWN_ACCOUNT"})
                elif isinstance(amount, bool) or not isinstance(amount, int) or amount <= 0:
                    rejected.append({"id": tid, "reason": "INVALID_AMOUNT"})
                elif src == dst:
                    rejected.append({"id": tid, "reason": "SELF_TRANSFER"})
                elif balances[src] < amount:
                    rejected.append({"id": tid, "reason": "INSUFFICIENT_FUNDS"})
                else:
                    balances[src] -= amount
                    balances[dst] += amount
                    succeeded.append(tid)

    thread_count = min(workers, max(1, total))
    threads = [threading.Thread(target=worker) for _ in range(thread_count)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    succeeded.sort()
    rejected.sort(key=lambda item: item["id"])
    return {"balances": balances, "succeeded": succeeded, "rejected": rejected}
''',
        "test_code": r'''def run_basic_tests(func):
    acc = {"A": 100, "B": 20, "C": 0}
    trs = [
        {"id": 1, "from": "A", "to": "B", "amount": 30},
        {"id": 2, "from": "B", "to": "C", "amount": 10},
        {"id": 3, "from": "A", "to": "Z", "amount": 5},
        {"id": 4, "from": "A", "to": "A", "amount": 1},
        {"id": 5, "from": "A", "to": "B", "amount": -3},
    ]
    out = func(acc, trs, workers=1)
    assert out["balances"] == {"A": 70, "B": 40, "C": 10}
    assert out["succeeded"] == [1, 2]
    assert out["rejected"] == [
        {"id": 3, "reason": "UNKNOWN_ACCOUNT"},
        {"id": 4, "reason": "SELF_TRANSFER"},
        {"id": 5, "reason": "INVALID_AMOUNT"},
    ]
    assert acc == {"A": 100, "B": 20, "C": 0}

    out_par = func(
        {"A": 10, "B": 0, "C": 5},
        [
            {"id": 1, "from": "A", "to": "B", "amount": 4},
            {"id": 2, "from": "C", "to": "A", "amount": 5},
        ],
        workers=4,
    )
    assert out_par["balances"] == {"A": 11, "B": 4, "C": 0}
    assert out_par["succeeded"] == [1, 2] and out_par["rejected"] == []


def run_edge_tests(func):
    try:
        func({"A": 1}, [], 0)
    except ValueError:
        pass
    else:
        raise AssertionError("workers < 1 必须抛出 ValueError")

    empty = func({"A": 5}, [], workers=3)
    assert empty == {"balances": {"A": 5}, "succeeded": [], "rejected": []}

    acc = {"A": 100, "B": 0}
    trs = [{"id": i, "from": "A", "to": "B", "amount": 10} for i in range(20)]
    out2 = func(acc, trs, workers=8)
    assert len(out2["succeeded"]) == 10 and len(out2["rejected"]) == 10
    assert out2["balances"] == {"A": 0, "B": 100}
    assert all(r["reason"] == "INSUFFICIENT_FUNDS" for r in out2["rejected"])
    assert acc == {"A": 100, "B": 0}

    acc3 = {"A": 100000, "B": 100000, "C": 100000, "D": 100000}
    pairs = [("A", "B"), ("B", "A"), ("C", "D"), ("D", "C"), ("A", "C"), ("B", "D")]
    trs3 = []
    for i in range(1200):
        f, t = pairs[i % len(pairs)]
        trs3.append({"id": i, "from": f, "to": t, "amount": 1})
    out3 = func(acc3, trs3, workers=8)
    assert len(out3["succeeded"]) == 1200 and out3["rejected"] == []
    assert sum(out3["balances"].values()) == 400000

    out4 = func({"A": 10, "B": 0}, [{"id": 1, "from": "A", "to": "B", "amount": True}], workers=2)
    assert out4["rejected"] == [{"id": 1, "reason": "INVALID_AMOUNT"}]
    assert out4["balances"] == {"A": 10, "B": 0}


def run_perf_test(func):
    import time
    import tracemalloc

    names = [f"acct{i}" for i in range(6)]
    acc = {n: 10 ** 9 for n in names}
    trs = []
    for i in range(20000):
        f = names[i % 6]
        t = names[(i * 5 + 1) % 6]
        trs.append({"id": i, "from": f, "to": t, "amount": (i % 7) + 1})
    exp = dict(acc)
    for tr in trs:
        exp[tr["from"]] -= tr["amount"]
        exp[tr["to"]] += tr["amount"]

    t0 = time.perf_counter()
    out = func(acc, trs, workers=8)
    dt = time.perf_counter() - t0
    assert out["balances"] == exp and len(out["succeeded"]) == 20000 and out["rejected"] == []
    assert dt < 1.2, f"too slow: {dt:.3f}s"

    tracemalloc.start()
    try:
        _ = func(acc, trs[:2000], workers=4)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert peak < 32 * 1024 * 1024, f"peak memory too high: {peak}"
''',
    },
    {
        "id": "ADV_03",
        "category": "Adversarial",
        "difficulty": "Extreme",
        "title": "异步公平读写锁",
        "entry_point": "create_fair_rwlock",
        "prompt": r'''请仅使用 Python 3.10+ 标准库实现可取消安全的异步公平读写锁工厂函数：
`def create_fair_rwlock() -> "FairRWLock":`

返回的对象须提供以下方法（可自定义类实现）：
- `async def acquire_read(self) -> None`
- `async def acquire_write(self) -> None`
- `def release_read(self) -> None`
- `def release_write(self) -> None`

【语义规约】
1. 读锁共享：当无写者持有锁且等待队列为空时，`acquire_read` 应立即成功（多个读任务可同时持有读锁）。
2. 写锁独占：写者持有锁时不允许任何读者或其他写者持有；写者之间互斥。
3. 单一 FIFO 等待队列 + 写者优先防饥饿：
   - 只要存在正在持有或正在等待的写者，新到达的读请求必须排队等待（不得插队）；
   - 当最后一个活跃读者释放且队首为写者时，授予队首写者；
   - 当写者释放后，若队首为一个或多个连续排队的读请求，则一次性同时授予这批连续读者，直到遇到下一个写者或队尾；若队首为写者（且无活跃读者），则授予该写者；
   - 空闲且等待队列为空时，写请求可立即获得。
4. 取消安全：等待中的任务被 `asyncio.Task.cancel()` 取消时，必须将其从等待队列中安全移除，不能阻塞后续读者或写者，也不能破坏活跃计数；若取消发生在刚获授权但协程尚未恢复执行的瞬间，也必须正确归还锁/计数并唤醒后续等待者。
5. 释放校验：在未持有对应锁时调用 `release_read`/`release_write` 必须抛出 `RuntimeError`；活跃读计数归零之前不得授予写者，活跃写者未释放前不得授予其他写者或读者。
''',
        "buggy_code": "",
        "reference_solution": r'''import asyncio
from collections import deque


class FairRWLock:
    def __init__(self) -> None:
        self._readers = 0
        self._writer = False
        self._queue: deque[tuple[str, asyncio.Future]] = deque()

    def _has_live_waiter(self) -> bool:
        return any(not fut.done() for _, fut in self._queue)

    def _clean_head(self) -> None:
        while self._queue and self._queue[0][1].done():
            self._queue.popleft()

    def _dispatch(self) -> None:
        self._clean_head()
        while self._queue:
            mode, fut = self._queue[0]
            if mode == "W":
                if self._writer or self._readers > 0:
                    return
                self._queue.popleft()
                self._writer = True
                fut.set_result(None)
                return
            if self._writer:
                return
            granted = 0
            while self._queue:
                m2, f2 = self._queue[0]
                if m2 != "R":
                    break
                self._queue.popleft()
                if not f2.done():
                    self._readers += 1
                    f2.set_result(None)
                    granted += 1
            if granted == 0:
                self._clean_head()
                continue
            return

    async def acquire_read(self) -> None:
        if not self._writer and not self._has_live_waiter():
            self._readers += 1
            self._dispatch()
            return
        fut = asyncio.get_running_loop().create_future()
        self._queue.append(("R", fut))
        try:
            await fut
        except asyncio.CancelledError:
            if fut.done() and not fut.cancelled():
                self._readers -= 1
                if self._readers == 0:
                    self._dispatch()
            else:
                self._dispatch()
            raise

    async def acquire_write(self) -> None:
        if not self._writer and self._readers == 0 and not self._has_live_waiter():
            self._writer = True
            self._dispatch()
            return
        fut = asyncio.get_running_loop().create_future()
        self._queue.append(("W", fut))
        try:
            await fut
        except asyncio.CancelledError:
            if fut.done() and not fut.cancelled():
                self._writer = False
                self._dispatch()
            else:
                self._dispatch()
            raise

    def release_read(self) -> None:
        if self._readers <= 0:
            raise RuntimeError("no active reader")
        self._readers -= 1
        if self._readers == 0:
            self._dispatch()

    def release_write(self) -> None:
        if not self._writer:
            raise RuntimeError("no active writer")
        self._writer = False
        self._dispatch()


def create_fair_rwlock() -> "FairRWLock":
    return FairRWLock()
''',
        "test_code": r'''import asyncio


def _drain(times=3):
    for _ in range(times):
        yield


def _spawn_read(rw, gate, acquired):
    async def body():
        await rw.acquire_read()
        acquired.set()
        await gate.wait()
        rw.release_read()
    return asyncio.create_task(body())


def _spawn_write(rw, gate, acquired):
    async def body():
        await rw.acquire_write()
        acquired.set()
        await gate.wait()
        rw.release_write()
    return asyncio.create_task(body())


def run_basic_tests(func):
    async def scenario1():
        rw = func()
        await rw.acquire_read()
        g2, a2 = asyncio.Event(), asyncio.Event()
        t2 = _spawn_read(rw, g2, a2)
        await a2.wait()
        gw, aw = asyncio.Event(), asyncio.Event()
        tw = _spawn_write(rw, gw, aw)
        for _ in _drain(3):
            await asyncio.sleep(0)
        assert not aw.is_set()
        gr, ar = asyncio.Event(), asyncio.Event()
        tr = _spawn_read(rw, gr, ar)
        for _ in _drain(3):
            await asyncio.sleep(0)
        assert not ar.is_set()
        rw.release_read()
        await asyncio.sleep(0)
        assert not aw.is_set()
        g2.set()
        await t2
        await asyncio.sleep(0)
        assert aw.is_set() and not ar.is_set()
        gw.set()
        await tw
        await asyncio.sleep(0)
        assert ar.is_set()
        gr.set()
        await tr

    async def scenario2():
        rw = func()
        await rw.acquire_read()
        gw1, aw1 = asyncio.Event(), asyncio.Event()
        tw1 = _spawn_write(rw, gw1, aw1)
        await asyncio.sleep(0)
        gr1, ar1 = asyncio.Event(), asyncio.Event()
        tr1 = _spawn_read(rw, gr1, ar1)
        await asyncio.sleep(0)
        gr2, ar2 = asyncio.Event(), asyncio.Event()
        tr2 = _spawn_read(rw, gr2, ar2)
        await asyncio.sleep(0)
        gw2, aw2 = asyncio.Event(), asyncio.Event()
        tw2 = _spawn_write(rw, gw2, aw2)
        for _ in _drain(3):
            await asyncio.sleep(0)
        assert not any(ev.is_set() for ev in (aw1, ar1, ar2, aw2))
        rw.release_read()
        await asyncio.sleep(0)
        assert aw1.is_set() and not ar1.is_set() and not ar2.is_set() and not aw2.is_set()
        gw1.set()
        await tw1
        await asyncio.sleep(0)
        assert ar1.is_set() and ar2.is_set() and not aw2.is_set()
        gr1.set()
        gr2.set()
        await tr1
        await tr2
        await asyncio.sleep(0)
        assert aw2.is_set()
        gw2.set()
        await tw2

    asyncio.run(scenario1())
    asyncio.run(scenario2())


def run_edge_tests(func):
    async def s1():
        rw = func()
        await rw.acquire_read()
        gw, aw = asyncio.Event(), asyncio.Event()
        tw = _spawn_write(rw, gw, aw)
        gr, ar = asyncio.Event(), asyncio.Event()
        tr = _spawn_read(rw, gr, ar)
        for _ in _drain(2):
            await asyncio.sleep(0)
        assert not aw.is_set() and not ar.is_set()
        tw.cancel()
        try:
            await tw
        except asyncio.CancelledError:
            pass
        else:
            raise AssertionError("等待写者应被取消")
        for _ in _drain(2):
            await asyncio.sleep(0)
        rw.release_read()
        for _ in _drain(2):
            await asyncio.sleep(0)
        assert ar.is_set()
        gr.set()
        await tr

    async def s2():
        rw = func()
        await rw.acquire_read()
        gw1, aw1 = asyncio.Event(), asyncio.Event()
        tw1 = _spawn_write(rw, gw1, aw1)
        gw2, aw2 = asyncio.Event(), asyncio.Event()
        tw2 = _spawn_write(rw, gw2, aw2)
        for _ in _drain(2):
            await asyncio.sleep(0)
        tw1.cancel()
        try:
            await tw1
        except asyncio.CancelledError:
            pass
        rw.release_read()
        await asyncio.sleep(0)
        assert aw2.is_set()
        gw2.set()
        await tw2

    async def s3():
        rw = func()
        await rw.acquire_write()
        gr1, ar1 = asyncio.Event(), asyncio.Event()
        tr1 = _spawn_read(rw, gr1, ar1)
        gr2, ar2 = asyncio.Event(), asyncio.Event()
        tr2 = _spawn_read(rw, gr2, ar2)
        for _ in _drain(2):
            await asyncio.sleep(0)
        tr1.cancel()
        try:
            await tr1
        except asyncio.CancelledError:
            pass
        rw.release_write()
        await asyncio.sleep(0)
        assert ar2.is_set()
        gr2.set()
        await tr2

    async def s4():
        rw = func()
        for fn in (rw.release_read, rw.release_write):
            try:
                fn()
            except RuntimeError:
                pass
            else:
                raise AssertionError("未持锁释放必须抛出 RuntimeError")
        # 新锁实例彼此独立
        rw2 = func()
        await rw2.acquire_write()
        rw2.release_write()

    asyncio.run(s1())
    asyncio.run(s2())
    asyncio.run(s3())
    asyncio.run(s4())
def run_perf_test(func):
    import time
    import tracemalloc

    async def workload(n_readers, n_writers, reps_r, reps_w):
        rw = func()
        active_readers = 0
        writer_active = False
        violations = 0
        done = 0

        async def reader():
            nonlocal active_readers, violations, done
            for _ in range(reps_r):
                await rw.acquire_read()
                if writer_active:
                    violations += 1
                active_readers += 1
                await asyncio.sleep(0)
                active_readers -= 1
                rw.release_read()
                done += 1

        async def writer():
            nonlocal writer_active, violations, done
            for _ in range(reps_w):
                await rw.acquire_write()
                if writer_active or active_readers != 0:
                    violations += 1
                writer_active = True
                await asyncio.sleep(0)
                writer_active = False
                rw.release_write()
                done += 1

        tasks = [asyncio.create_task(reader()) for _ in range(n_readers)]
        tasks += [asyncio.create_task(writer()) for _ in range(n_writers)]
        await asyncio.gather(*tasks)
        return violations, done

    t0 = time.perf_counter()
    violations, done = asyncio.run(workload(80, 30, 3, 2))
    dt = time.perf_counter() - t0
    assert violations == 0 and done == 80 * 3 + 30 * 2
    assert dt < 0.8, f"too slow: {dt:.3f}s"

    tracemalloc.start()
    try:
        v2, d2 = asyncio.run(workload(20, 10, 2, 1))
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert v2 == 0 and d2 == 20 * 2 + 10 * 1
    assert peak < 24 * 1024 * 1024, f"peak memory too high: {peak}"
''',
    },
    {
        "id": "ADV_04",
        "category": "Adversarial",
        "difficulty": "Hard",
        "title": "位流遥测帧解码器",
        "entry_point": "decode_telemetry_frames",
        "prompt": r'''请仅使用 Python 3.10+ 标准库实现紧凑位流遥测帧批量解码函数：
`def decode_telemetry_frames(data: bytes) -> list[dict]:`

【帧格式】输入 `data` 为 0 个或多个首尾相接的帧；每帧由 2 字节大端头部、位打包读数区和 1 字节 CRC-8 校验组成：
1. 16 位头部（大端无符号，记作 h）位域（从高位到低位）：
   - bit15~12：签名，必须为 `0xA`，否则抛 `ValueError`；
   - bit11~9：通道号 `channel`（0~7）；
   - bit8~4：读数个数 `count`（0~31）；
   - bit3~0：标志位 `flags`，仅 bit0、bit1 允许为 1，若 `flags & 0b1100 != 0` 抛 `ValueError`。
2. 读数位宽由通道号决定：channel 为 0~2 时 8 位；3~5 时 12 位；6~7 时 16 位。`count` 个读数按 **MSB-first** 紧密拼接（无字节对齐，跨字节边界连续存放）；最后不足 1 字节的低位补 0（补位必须全为 0，否则抛 `ValueError`）。读数区字节数为 `ceil(count * width / 8)`。
3. 每个读数的位模式先按位宽原样读出为无符号整数；若 `flags & 0x2`（有符号模式）为真，则按二进制补码符号扩展为有符号整数（如 12 位 `0xFFF` → `-1`）。
4. 若 `flags & 0x1`（差分模式）为真，则第 1 个解码值不变，之后每个值为「前一个解码值 + 当前差值」的累加和；有符号性在累加之前逐项应用，累加结果不再按位宽截断。否则直接使用符号扩展后的值。
5. 帧末尾 1 字节为 CRC-8/ATM 校验：多项式 `0x07`（x^8+x^2+x+1），初值 `0x00`，输入反转/输出反转均关闭，最终异或 `0x00`；计算范围为该帧的 2 字节头部 + 读数区字节（不含 CRC 自身），校验失败抛 `ValueError`。
6. 若输入在读取头部/读数区/CRC 时字节数不足，抛 `ValueError`。`data` 为空（`b""`）时返回 `[]`。
7. 返回列表每个元素为 `{"channel": int, "values": list[int]}`，顺序与帧顺序一致。
''',
        "buggy_code": "",
        "reference_solution": r'''class _BitReader:
    __slots__ = ("data", "bitpos")

    def __init__(self, data: bytes) -> None:
        self.data = data
        self.bitpos = 0

    def read(self, n: int) -> int:
        out = 0
        while n > 0:
            byte_index = self.bitpos >> 3
            bit_offset = self.bitpos & 7
            take = 8 - bit_offset
            if take > n:
                take = n
            shift = 8 - bit_offset - take
            chunk = (self.data[byte_index] >> shift) & ((1 << take) - 1)
            out = (out << take) | chunk
            self.bitpos += take
            n -= take
        return out


def _crc8(buf: bytes) -> int:
    crc = 0
    for b in buf:
        crc ^= b
        for _ in range(8):
            if crc & 0x80:
                crc = ((crc << 1) ^ 0x07) & 0xFF
            else:
                crc = (crc << 1) & 0xFF
    return crc


_WIDTHS = (8, 8, 8, 12, 12, 12, 16, 16)


def decode_telemetry_frames(data: bytes) -> list[dict]:
    result: list[dict] = []
    pos = 0
    n = len(data)
    while pos < n:
        if n - pos < 2:
            raise ValueError("truncated header")
        h = (data[pos] << 8) | data[pos + 1]
        if (h >> 12) != 0xA:
            raise ValueError("bad signature")
        channel = (h >> 9) & 0x7
        count = (h >> 4) & 0x1F
        flags = h & 0xF
        if flags & 0xC:
            raise ValueError("reserved flags set")
        width = _WIDTHS[channel]
        payload_bits = count * width
        payload_len = (payload_bits + 7) // 8
        frame_len = 2 + payload_len + 1
        if n - pos < frame_len:
            raise ValueError("truncated frame")
        payload = data[pos + 2:pos + 2 + payload_len]
        stored_crc = data[pos + 2 + payload_len]
        if _crc8(data[pos:pos + 2 + payload_len]) != stored_crc:
            raise ValueError("crc mismatch")
        reader = _BitReader(payload)
        signed = bool(flags & 0x2)
        delta = bool(flags & 0x1)
        sign_bit = 1 << (width - 1)
        modulus = 1 << width
        values: list[int] = []
        prev = 0
        for i in range(count):
            raw = reader.read(width)
            if signed and (raw & sign_bit):
                raw -= modulus
            if delta and i > 0:
                prev = prev + raw
            else:
                prev = raw
            values.append(prev)
        pad = (-payload_bits) % 8
        if pad and reader.read(pad) != 0:
            raise ValueError("non-zero padding bits")
        result.append({"channel": channel, "values": values})
        pos += frame_len
    return result
''',
        "test_code": r'''import random

_WIDTHS = (8, 8, 8, 12, 12, 12, 16, 16)


def _crc8(buf):
    crc = 0
    for b in buf:
        crc ^= b
        for _ in range(8):
            if crc & 0x80:
                crc = ((crc << 1) ^ 0x07) & 0xFF
            else:
                crc = (crc << 1) & 0xFF
    return crc


def _make_frame(channel, values, flags=0, count=None, pad_nonzero=False, bad_crc=False, sig=0xA, truncate=0):
    if count is None:
        count = len(values)
    width = _WIDTHS[channel]
    mask = (1 << width) - 1
    delta = bool(flags & 1)
    stored = []
    prev = 0
    for i, v in enumerate(values[:count]):
        raw = (v - prev) if (delta and i > 0) else v
        prev = v
        stored.append(raw & mask)
    bitstr = "".join(format(x, f"0{width}b") for x in stored)
    if pad_nonzero and len(bitstr) % 8:
        bitstr += "1" + "0" * (7 - len(bitstr) % 8)
    payload = bytes(int(bitstr[i:i + 8].ljust(8, "0"), 2) for i in range(0, len(bitstr), 8)) if bitstr else b""
    header = ((sig & 0xF) << 12) | (channel << 9) | ((count & 0x1F) << 4) | (flags & 0xF)
    head = bytes([(header >> 8) & 0xFF, header & 0xFF])
    crc = _crc8(head + payload)
    if bad_crc:
        crc ^= 0xFF
    frame = head + payload + bytes([crc])
    if truncate:
        frame = frame[:-truncate]
    return frame


def _expect_value_error(func, payload):
    try:
        func(payload)
    except ValueError:
        return
    raise AssertionError("应抛出 ValueError")


def run_basic_tests(func):
    assert _make_frame(3, [100, 200]) == bytes.fromhex("a6200640c826")
    f1 = _make_frame(3, [100, 200], flags=0)
    f2 = _make_frame(6, [1000, -50, 25], flags=2)
    f3 = _make_frame(1, [10, 13, 20], flags=1)
    out = func(f1 + f2 + f3)
    assert out == [
        {"channel": 3, "values": [100, 200]},
        {"channel": 6, "values": [1000, -50, 25]},
        {"channel": 1, "values": [10, 13, 20]},
    ]
    f4 = _make_frame(4, [10, 5, 20, -3], flags=3)
    assert func(f4) == [{"channel": 4, "values": [10, 5, 20, -3]}]


def run_edge_tests(func):
    assert func(b"") == []
    assert func(_make_frame(7, [], flags=0)) == [{"channel": 7, "values": []}]
    assert func(_make_frame(0, [-128, 127], flags=2)) == [{"channel": 0, "values": [-128, 127]}]
    assert func(_make_frame(7, [0, 65535], flags=1)) == [{"channel": 7, "values": [0, 65535]}]
    assert func(_make_frame(5, [-2048, 0, 2047], flags=2)) == [{"channel": 5, "values": [-2048, 0, 2047]}]

    _expect_value_error(func, _make_frame(0, [1], sig=0xB))
    _expect_value_error(func, _make_frame(0, [1], flags=4))
    _expect_value_error(func, _make_frame(0, [1], flags=8))
    _expect_value_error(func, _make_frame(0, [1], bad_crc=True))
    _expect_value_error(func, _make_frame(3, [100], pad_nonzero=True))
    _expect_value_error(func, _make_frame(0, [1], truncate=1))
    _expect_value_error(func, b"\x00")
    good = _make_frame(0, [1])
    _expect_value_error(func, good + b"\xA0")


def run_perf_test(func):
    import time
    import tracemalloc

    rng = random.Random(2026)
    frames = []
    expected = []
    for _ in range(1500):
        ch = rng.randrange(8)
        cnt = rng.randint(4, 24)
        flags = rng.choice([0, 1, 2, 3])
        width = _WIDTHS[ch]
        if flags & 1:
            if flags & 2:
                vals = [rng.randint(-20, 20)]
                for _ in range(cnt - 1):
                    vals.append(vals[-1] + rng.randint(-50, 50))
            else:
                vals = [rng.randint(0, 50)]
                for _ in range(cnt - 1):
                    vals.append(vals[-1] + rng.randint(0, 30))
        else:
            if flags & 2:
                lo = -(1 << (width - 1))
                hi = (1 << (width - 1)) - 1
                vals = [rng.randint(max(lo, -1000), min(hi, 1000)) for _ in range(cnt)]
            else:
                hi = min((1 << width) - 1, 1000)
                vals = [rng.randint(0, hi) for _ in range(cnt)]
        frames.append(_make_frame(ch, vals, flags=flags))
        expected.append({"channel": ch, "values": vals})

    blob = b"".join(frames)
    t0 = time.perf_counter()
    out = func(blob)
    dt = time.perf_counter() - t0
    assert out == expected
    assert dt < 0.8, f"too slow: {dt:.3f}s"

    tracemalloc.start()
    try:
        out2 = func(b"".join(frames[:300]))
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert out2 == expected[:300]
    assert peak < 24 * 1024 * 1024, f"peak memory too high: {peak}"
''',
    },
    {
        "id": "ADV_05",
        "category": "Adversarial",
        "difficulty": "Extreme",
        "title": "IPv4分片重组与校验",
        "entry_point": "reassemble_ipv4_packets",
        "prompt": r'''请仅使用 Python 3.10+ 标准库实现带合法性校验的 IPv4 分片重组函数：
`def reassemble_ipv4_packets(packets: list[bytes]) -> list[dict]:`

【报文解析与校验】输入 `packets` 中每项为一个可能含尾部填充字节的原始 IPv4 报文（从版本/IHL 字节开始，不含链路层头部）。仅接受同时满足以下全部条件的报文，否则静默丢弃该报文：
1. 长度至少 20 字节；首字节高 4 位版本号必须为 4；低 4 位 IHL 必须在 5~15 之间；`IHL * 4 <= len(packet)`。
2. 头部 16 位总长度 `total_length`（大端）必须满足 `IHL * 4 <= total_length <= len(packet)`；仅将 `[IHL*4, total_length)` 作为负载，忽略 `total_length` 之后的尾部填充字节。
3. 16 位标志/片偏移字段中：保留位（bit15，即 `0x8000`）必须为 0；DF 为 `flags & 0x4000`；MF 为 `flags & 0x2000`；片偏移为 `(flags & 0x1FFF) * 8`（字节）。
4. 头部 16 位反码校验和必须正确：将 20~60 字节头部按 16 位大端字求和（含校验和字段本身），折叠进位后结果应为 `0xFFFF`。
5. 若 `MF == 0` 且片偏移 `== 0`，则为完整未分片报文，直接成为一个数据报；否则为分片。
6. 对于分片：若 `MF == 1` 且负载长度不是 8 的倍数，丢弃该报文；若分片负载长度为 0 丢弃该报文；若分片偏移 + 负载长度 > 65535，丢弃该报文。

【分片重组】按四元组 `(src, dst, protocol, identification)` 分组，其中 `src`/`dst` 为点分十进制 IPv4 字符串，`protocol` 为 8 位协议号，`identification` 为 16 位标识：
1. 一个数据报由满足以下条件的唯一分片集合组成：存在且仅存在一个 `MF == 0` 的尾分片；各分片负载覆盖区间 `[offset, offset + len)` 必须从 0 开始连续无缝拼接至尾分片末端，且任意两个分片的字节区间不得重叠（相同区间重复出现也算重叠）。
2. 出现以下任一情况的四元组整组丢弃，不得输出：分片区间存在重叠；出现两个及以上 `MF == 0` 的分片；缺失中间区间（无法从 0 连续覆盖到尾分片末端）；某分片越过尾分片末端。
3. 每个完整数据报按 `(src, dst, protocol, identification)` 元组升序输出为 `{"src": str, "dst": str, "proto": int, "id": int, "payload": bytes}`。未分片报文负载允许为空字节串。
''',
        "buggy_code": "",
        "reference_solution": r'''import struct


def _parse_ipv4(packet: bytes):
    if len(packet) < 20:
        return None
    first = packet[0]
    version = first >> 4
    ihl = first & 0x0F
    if version != 4 or ihl < 5 or ihl > 15:
        return None
    header_len = ihl * 4
    if header_len > len(packet):
        return None
    total_length = struct.unpack_from("!H", packet, 2)[0]
    if total_length < header_len or total_length > len(packet):
        return None
    flags_offset = struct.unpack_from("!H", packet, 6)[0]
    if flags_offset & 0x8000:
        return None
    # 头部反码校验
    s = 0
    for i in range(0, header_len, 2):
        s += (packet[i] << 8) | packet[i + 1]
    while s >> 16:
        s = (s & 0xFFFF) + (s >> 16)
    if s != 0xFFFF:
        return None
    ident = struct.unpack_from("!H", packet, 4)[0]
    mf = bool(flags_offset & 0x2000)
    offset = (flags_offset & 0x1FFF) * 8
    proto = packet[9]
    src = ".".join(str(b) for b in packet[12:16])
    dst = ".".join(str(b) for b in packet[16:20])
    payload = packet[header_len:total_length]
    unfragmented = (not mf) and offset == 0
    if not unfragmented:
        if len(payload) == 0:
            return None
        if mf and (len(payload) % 8 != 0):
            return None
    if offset + len(payload) > 65535:
        return None
    return (src, dst, proto, ident, offset, payload, mf)


def reassemble_ipv4_packets(packets: list[bytes]) -> list[dict]:
    groups: dict[tuple, list[tuple]] = {}
    for packet in packets:
        parsed = _parse_ipv4(packet)
        if parsed is None:
            continue
        src, dst, proto, ident, offset, payload, mf = parsed
        key = (src, dst, proto, ident)
        groups.setdefault(key, []).append((offset, payload, mf))

    result: list[dict] = []
    for key in sorted(groups):
        frags = groups[key]
        tails = [f for f in frags if not f[2]]
        if len(tails) != 1:
            continue
        tail = tails[0]
        total_end = tail[0] + len(tail[1])
        ordered = sorted(frags, key=lambda f: (f[0], len(f[1])))
        cur = 0
        valid = True
        for offset, payload, _mf in ordered:
            if offset != cur:
                valid = False
                break
            cur = offset + len(payload)
        if not valid or cur != total_end:
            continue
        payload = b"".join(f[1] for f in ordered)
        src, dst, proto, ident = key
        result.append({
            "src": src,
            "dst": dst,
            "proto": proto,
            "id": ident,
            "payload": payload,
        })
    return result
''',
        "test_code": r'''import struct


def _make_packet(src, dst, ident, proto, payload, offset=0, mf=False, df=False,
                 ihl=5, options=b"", ttl=64, bad_checksum=False,
                 total_length=None, trailing=b"", version=4, reserved=False,
                 raw_total_length=None):
    hlen = ihl * 4
    src_b = bytes(int(x) for x in src.split("."))
    dst_b = bytes(int(x) for x in dst.split("."))
    opt = options + b"\x00" * max(0, hlen - 20 - len(options))
    opt = opt[:max(0, hlen - 20)]
    if total_length is None:
        total_length = hlen + len(payload)
    if raw_total_length is not None:
        total_length = raw_total_length
    flags_offset = (0x4000 if df else 0) | (0x2000 if mf else 0) | (0x8000 if reserved else 0) | ((offset // 8) & 0x1FFF)
    base = struct.pack(
        "!BBHHHBBH4s4s",
        (version << 4) | ihl,
        0,
        total_length,
        ident,
        flags_offset,
        ttl,
        proto,
        0,
        src_b,
        dst_b,
    )
    hdr = base + opt
    words = struct.unpack("!%dH" % (len(hdr) // 2), hdr)
    s = sum(words)
    while s >> 16:
        s = (s & 0xFFFF) + (s >> 16)
    checksum = (~s) & 0xFFFF
    if bad_checksum:
        checksum ^= 0x1234
    hdr = hdr[:10] + struct.pack("!H", checksum) + hdr[12:]
    return hdr + payload + trailing


def run_basic_tests(func):
    p1 = _make_packet("10.0.0.1", "10.0.0.2", 7, 17, b"hello", df=True)
    p2 = _make_packet("10.0.0.2", "10.0.0.1", 9, 6, b"world!")
    out = func([p1, p2])
    assert out == [
        {"src": "10.0.0.1", "dst": "10.0.0.2", "proto": 17, "id": 7, "payload": b"hello"},
        {"src": "10.0.0.2", "dst": "10.0.0.1", "proto": 6, "id": 9, "payload": b"world!"},
    ]
    payload = bytes(range(24))
    frags = [
        _make_packet("192.168.1.1", "192.168.1.2", 100, 17, payload[0:8], offset=0, mf=True),
        _make_packet("192.168.1.1", "192.168.1.2", 100, 17, payload[8:16], offset=8, mf=True),
        _make_packet("192.168.1.1", "192.168.1.2", 100, 17, payload[16:24], offset=16, mf=False),
    ]
    out2 = func([frags[1], frags[2], frags[0]])
    assert out2 == [{"src": "192.168.1.1", "dst": "192.168.1.2", "proto": 17, "id": 100, "payload": payload}]


def run_edge_tests(func):
    # 空负载未分片报文 + IP options + 尾部填充字节
    p_empty = _make_packet("1.1.1.1", "2.2.2.2", 1, 1, b"")
    assert func([p_empty]) == [{"src": "1.1.1.1", "dst": "2.2.2.2", "proto": 1, "id": 1, "payload": b""}]

    p_opt = _make_packet("1.1.1.1", "2.2.2.2", 2, 6, b"payload", ihl=6, options=b"\x01\x01\x01\x00")
    assert func([p_opt]) == [{"src": "1.1.1.1", "dst": "2.2.2.2", "proto": 6, "id": 2, "payload": b"payload"}]

    p_pad = _make_packet("1.1.1.1", "2.2.2.2", 3, 6, b"data", trailing=b"\xde\xad\xbe\xef")
    assert func([p_pad]) == [{"src": "1.1.1.1", "dst": "2.2.2.2", "proto": 6, "id": 3, "payload": b"data"}]

    # 各类非法报文静默丢弃
    assert func([_make_packet("1.1.1.1", "2.2.2.2", 4, 6, b"x", bad_checksum=True)]) == []
    assert func([_make_packet("1.1.1.1", "2.2.2.2", 5, 6, b"x", reserved=True)]) == []
    assert func([_make_packet("1.1.1.1", "2.2.2.2", 6, 6, b"x", version=6)]) == []
    assert func([_make_packet("1.1.1.1", "2.2.2.2", 7, 6, b"x", raw_total_length=200)]) == []
    assert func([b"\x45" * 19]) == []

    # MF=1 非 8 字节倍数分片被丢弃导致组不完整
    good_tail = _make_packet("9.9.9.9", "8.8.8.8", 10, 17, b"abcdefgh", offset=8, mf=False)
    bad_head = _make_packet("9.9.9.9", "8.8.8.8", 10, 17, b"1234567", offset=0, mf=True)
    assert func([bad_head, good_tail]) == []

    # 中间缺口
    f0 = _make_packet("9.9.9.9", "8.8.8.8", 11, 17, b"a" * 8, offset=0, mf=True)
    f2 = _make_packet("9.9.9.9", "8.8.8.8", 11, 17, b"b" * 8, offset=16, mf=False)
    assert func([f0, f2]) == []

    # 重叠分片整组丢弃（偏移量必须是 8 字节对齐，否则无法写入 IPv4 头部）
    o0 = _make_packet("9.9.9.9", "8.8.8.8", 12, 17, b"a" * 16, offset=0, mf=True)
    o1 = _make_packet("9.9.9.9", "8.8.8.8", 12, 17, b"b" * 8, offset=8, mf=False)
    assert func([o0, o1]) == []

    # 重复分片视为重叠
    d0 = _make_packet("9.9.9.9", "8.8.8.8", 13, 17, b"a" * 8, offset=0, mf=True)
    d1 = _make_packet("9.9.9.9", "8.8.8.8", 13, 17, b"a" * 8, offset=0, mf=True)
    d2 = _make_packet("9.9.9.9", "8.8.8.8", 13, 17, b"c" * 8, offset=8, mf=False)
    assert func([d0, d1, d2]) == []

    # 两个尾分片（偏移 0 且 MF=0 按题面属于完整报文，这里改用非零偏移避免歧义）
    t1 = _make_packet("9.9.9.9", "8.8.8.8", 14, 17, b"a" * 8, offset=8, mf=False)
    t2 = _make_packet("9.9.9.9", "8.8.8.8", 14, 17, b"b" * 8, offset=16, mf=False)
    assert func([t1, t2]) == []

    # 越过尾分片末端
    x0 = _make_packet("9.9.9.9", "8.8.8.8", 15, 17, b"a" * 24, offset=0, mf=True)
    x1 = _make_packet("9.9.9.9", "8.8.8.8", 15, 17, b"b" * 8, offset=8, mf=False)
    assert func([x0, x1]) == []

    # 不同 protocol / identification 分组互不干扰
    g1 = _make_packet("9.9.9.9", "8.8.8.8", 20, 17, b"a" * 8, offset=0, mf=True)
    g2 = _make_packet("9.9.9.9", "8.8.8.8", 20, 17, b"b" * 8, offset=8, mf=False)
    g3 = _make_packet("9.9.9.9", "8.8.8.8", 20, 6, b"x" * 8, offset=0, mf=False)
    out = func([g1, g2, g3])
    assert len(out) == 2 and out[0]["proto"] == 6 and out[1]["payload"] == b"a" * 8 + b"b" * 8


def run_perf_test(func):
    import time
    import tracemalloc

    packets = []
    expected = []
    payload = bytes((i * 13) % 256 for i in range(1024))
    for idx in range(300):
        ident = idx + 1
        src = "10.0.0.1"
        dst = "10.0.1.1"
        for f in range(8):
            chunk = payload[f * 128:(f + 1) * 128]
            packets.append(_make_packet(src, dst, ident, 17, chunk, offset=f * 128, mf=(f < 7)))
        expected.append({"src": src, "dst": dst, "proto": 17, "id": ident, "payload": payload})
    original_order = list(packets)
    rng = __import__("random").Random(7)
    rng.shuffle(packets)
    expected.sort(key=lambda d: (d["src"], d["dst"], d["proto"], d["id"]))

    t0 = time.perf_counter()
    out = func(packets)
    dt = time.perf_counter() - t0
    assert out == expected
    assert dt < 1.0, f"too slow: {dt:.3f}s"

    tracemalloc.start()
    try:
        out2 = func(original_order[:80])
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert len(out2) == 10
    assert peak < 32 * 1024 * 1024, f"peak memory too high: {peak}"
''',
    },
]
