import threading
from concurrent.futures import ThreadPoolExecutor


def run_parallel_transfers(accounts: dict[str, int], transfers: list[dict], workers: int = 4) -> dict:
    if workers < 1:
        raise ValueError("workers must be >= 1")
    balances = dict(accounts)
    lock = threading.Lock()
    succeeded: list[int] = []
    rejected: list[dict] = []

    def handle(t: dict) -> None:
        src, dst, amt, tid = t["from"], t["to"], t["amount"], t["id"]
        with lock:
            if src not in balances or dst not in balances:
                reason = "UNKNOWN_ACCOUNT"
            elif not isinstance(amt, int) or isinstance(amt, bool) or amt <= 0:
                reason = "INVALID_AMOUNT"
            elif src == dst:
                reason = "SELF_TRANSFER"
            elif balances[src] < amt:
                reason = "INSUFFICIENT_FUNDS"
            else:
                balances[src] -= amt
                balances[dst] += amt
                succeeded.append(tid)
                return
            rejected.append({"id": tid, "reason": reason})

    with ThreadPoolExecutor(max_workers=workers) as ex:
        list(ex.map(handle, transfers))
    return {
        "balances": balances,
        "succeeded": sorted(succeeded),
        "rejected": sorted(rejected, key=lambda x: x["id"]),
    }
