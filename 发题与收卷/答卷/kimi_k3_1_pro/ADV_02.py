import threading
from concurrent.futures import ThreadPoolExecutor


def run_parallel_transfers(accounts: dict[str, int], transfers: list[dict], workers: int = 4) -> dict:
    if workers < 1:
        raise ValueError("workers must be positive")
    balances = dict(accounts)
    lock = threading.Lock()
    succeeded = []
    rejected = []

    def process(transfer):
        transfer_id = transfer["id"]
        source = transfer["from"]
        destination = transfer["to"]
        amount = transfer["amount"]
        with lock:
            if source not in balances or destination not in balances:
                reason = "UNKNOWN_ACCOUNT"
            elif type(amount) is not int or amount <= 0:
                reason = "INVALID_AMOUNT"
            elif source == destination:
                reason = "SELF_TRANSFER"
            elif balances[source] < amount:
                reason = "INSUFFICIENT_FUNDS"
            else:
                balances[source] -= amount
                balances[destination] += amount
                succeeded.append(transfer_id)
                return
            rejected.append({"id": transfer_id, "reason": reason})

    with ThreadPoolExecutor(max_workers=workers) as executor:
        list(executor.map(process, transfers))
    succeeded.sort()
    rejected.sort(key=lambda item: item["id"])
    return {"balances": balances, "succeeded": succeeded, "rejected": rejected}
