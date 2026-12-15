import threading


def run_parallel_transfers(accounts: dict[str, int], transfers: list[dict], workers: int = 4) -> dict:
    if workers < 1:
        raise ValueError("workers 必须 >= 1")

    balances = dict(accounts)
    n = len(transfers)

    lock = threading.Lock()
    cursor = [0]
    succeeded: list[int] = []
    rejected: list[dict] = []

    def process(t: dict) -> None:
        tid = t.get("id")
        src = t.get("from")
        dst = t.get("to")
        amt = t.get("amount")

        if src not in balances or dst not in balances:
            rejected.append({"id": tid, "reason": "UNKNOWN_ACCOUNT"})
            return
        if isinstance(amt, bool) or not isinstance(amt, int) or amt <= 0:
            rejected.append({"id": tid, "reason": "INVALID_AMOUNT"})
            return
        if src == dst:
            rejected.append({"id": tid, "reason": "SELF_TRANSFER"})
            return
        if balances[src] < amt:
            rejected.append({"id": tid, "reason": "INSUFFICIENT_FUNDS"})
            return

        balances[src] -= amt
        balances[dst] += amt
        succeeded.append(tid)

    def worker() -> None:
        while True:
            with lock:
                i = cursor[0]
                if i >= n:
                    return
                cursor[0] = i + 1
                process(transfers[i])

    if n > 0:
        k = workers if workers < n else n
        threads = [threading.Thread(target=worker) for _ in range(k)]
        for th in threads:
            th.start()
        for th in threads:
            th.join()

    succeeded.sort()
    rejected.sort(key=lambda x: x["id"])

    return {"balances": balances, "succeeded": succeeded, "rejected": rejected}
