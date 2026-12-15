import threading
from concurrent.futures import ThreadPoolExecutor


def run_parallel_transfers(
    accounts: dict[str, int],
    transfers: list[dict],
    workers: int = 4,
) -> dict:
    if workers < 1:
        raise ValueError("workers must be >= 1")

    balances = dict(accounts)  # copy; never mutate input
    lock = threading.Lock()
    succeeded = []
    rejected = []

    def process(tr):
        tid = tr.get("id")
        src = tr.get("from")
        dst = tr.get("to")
        amount = tr.get("amount")
        with lock:
            # Fixed-priority validation, first hit wins.
            if src not in balances or dst not in balances:
                reason = "UNKNOWN_ACCOUNT"
            elif not isinstance(amount, int) or isinstance(amount, bool) or amount <= 0:
                reason = "INVALID_AMOUNT"
            elif src == dst:
                reason = "SELF_TRANSFER"
            elif balances[src] < amount:
                reason = "INSUFFICIENT_FUNDS"
            else:
                reason = None
            if reason is not None:
                return ("reject", tid, reason)
            balances[src] -= amount
            balances[dst] += amount
            return ("ok", tid, None)

    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(process, transfers))

    for status, tid, reason in results:
        if status == "ok":
            succeeded.append(tid)
        else:
            rejected.append({"id": tid, "reason": reason})

    succeeded.sort()
    rejected.sort(key=lambda x: x["id"])
    return {"balances": balances, "succeeded": succeeded, "rejected": rejected}
