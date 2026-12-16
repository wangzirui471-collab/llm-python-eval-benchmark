from collections import deque
from copy import deepcopy
from decimal import Decimal, ROUND_HALF_UP, localcontext
import hashlib
import heapq


def replay_event_store(snapshot: dict | None, events: list[dict], max_reorder_window: int) -> dict:
    last_seq = 0
    balances = {}
    seen_keys = set()
    if snapshot:
        last_seq = int(snapshot.get("last_seq", 0))
        balances = {str(account): int(value) for account, value in (snapshot.get("balances", {}) or {}).items()}
        seen_keys = {str(key) for key in (snapshot.get("seen_keys", []) or [])}
    applied = []
    deduped = []
    rejected = []
    pending = {}

    def apply(event):
        nonlocal last_seq
        sequence = int(event["seq"])
        key = str(event.get("idempotency_key", "")).strip()
        account = str(event.get("account", "")).strip()
        delta = int(event.get("delta", 0))
        kind = str(event.get("kind", "")).strip().upper()
        if key and key in seen_keys:
            deduped.append(key)
            last_seq = sequence
            return
        if key:
            seen_keys.add(key)
        current = balances.get(account, 0)
        accepted = True
        if kind == "DEPOSIT":
            if delta >= 0:
                balances[account] = current + delta
            else:
                accepted = False
        elif kind == "WITHDRAW":
            if delta < 0 and current + delta >= 0:
                balances[account] = current + delta
            else:
                accepted = False
        elif kind == "ADJUST":
            balances[account] = current + delta
        else:
            accepted = False
        applied.append(sequence)
        if not accepted:
            rejected.append(sequence)
        last_seq = sequence

    def drain():
        while last_seq + 1 in pending:
            apply(pending.pop(last_seq + 1))

    for raw in events or []:
        if not isinstance(raw, dict) or "seq" not in raw:
            continue
        try:
            sequence = int(raw["seq"])
        except (TypeError, ValueError):
            continue
        if sequence <= last_seq:
            key = str(raw.get("idempotency_key", "")).strip()
            if key and key in seen_keys:
                deduped.append(key)
        elif sequence == last_seq + 1:
            apply(raw)
            drain()
        elif sequence not in pending:
            pending[sequence] = raw
    return {"last_seq": last_seq, "balances": {key: balances[key] for key in sorted(balances)},
            "applied_seqs": applied, "deduped_keys": deduped, "rejected_seqs": rejected,
            "stalled_seqs": sorted(pending)}
