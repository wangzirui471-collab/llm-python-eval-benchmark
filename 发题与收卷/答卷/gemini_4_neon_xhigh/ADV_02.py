from concurrent.futures import ThreadPoolExecutor
import threading


def run_parallel_transfers(
    accounts: dict[str, int],
    transfers: list[dict],
    workers: int = 4,
) -> dict:
    if workers < 1:
        raise ValueError("workers must be >= 1")

    balances = {k: int(v) for k, v in accounts.items()}
    locks = {k: threading.Lock() for k in balances}
    res_lock = threading.Lock()
    succeeded: list[int] = []
    rejected: list[dict] = []

    def process_one(tx: dict) -> None:
        tid = tx["id"]
        src = tx["from"]
        dst = tx["to"]
        amt = tx["amount"]

        if src not in balances or dst not in balances:
            with res_lock:
                rejected.append({"id": tid, "reason": "UNKNOWN_ACCOUNT"})
            return
        if not isinstance(amt, int) or isinstance(amt, bool) or amt <= 0:
            with res_lock:
                rejected.append({"id": tid, "reason": "INVALID_AMOUNT"})
            return
        if src == dst:
            with res_lock:
                rejected.append({"id": tid, "reason": "SELF_TRANSFER"})
            return

        first, second = (src, dst) if src < dst else (dst, src)
        with locks[first]:
            with locks[second]:
                if balances[src] < amt:
                    with res_lock:
                        rejected.append({"id": tid, "reason": "INSUFFICIENT_FUNDS"})
                    return
                balances[src] -= amt
                balances[dst] += amt
        with res_lock:
            succeeded.append(tid)

    with ThreadPoolExecutor(max_workers=workers) as ex:
        list(ex.map(process_one, transfers))

    succeeded.sort()
    rejected.sort(key=lambda x: x["id"])
    return {"balances": balances, "succeeded": succeeded, "rejected": rejected}
