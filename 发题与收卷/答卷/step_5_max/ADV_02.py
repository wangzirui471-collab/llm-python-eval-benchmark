import asyncio
from collections import deque
from concurrent.futures import ThreadPoolExecutor
import heapq
import re
import socket
import struct
import threading
import weakref


def run_parallel_transfers(accounts: dict[str, int], transfers: list[dict], workers: int = 4) -> dict:
    if workers < 1:
        raise ValueError("workers must be positive")
    balances = dict(accounts)
    count = len(transfers)
    if count == 0:
        return {"balances": balances, "succeeded": [], "rejected": []}
    condition = threading.Condition()
    next_turn = 0
    succeeded = []
    rejected = []

    def worker(index):
        nonlocal next_turn
        transfer = transfers[index]
        with condition:
            while next_turn != index:
                condition.wait()
            source = transfer.get("from")
            destination = transfer.get("to")
            amount = transfer.get("amount")
            reason = None
            if source not in balances or destination not in balances:
                reason = "UNKNOWN_ACCOUNT"
            elif not isinstance(amount, int) or isinstance(amount, bool) or amount <= 0:
                reason = "INVALID_AMOUNT"
            elif source == destination:
                reason = "SELF_TRANSFER"
            elif balances[source] < amount:
                reason = "INSUFFICIENT_FUNDS"
            if reason is None:
                balances[source] -= amount
                balances[destination] += amount
                succeeded.append(transfer.get("id"))
            else:
                rejected.append({"id": transfer.get("id"), "reason": reason})
            next_turn += 1
            condition.notify_all()

    with ThreadPoolExecutor(max_workers=min(workers, count)) as executor:
        list(executor.map(worker, range(count)))
    succeeded.sort()
    rejected.sort(key=lambda row: row["id"])
    return {"balances": balances, "succeeded": succeeded, "rejected": rejected}
