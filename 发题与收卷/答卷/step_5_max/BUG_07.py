from collections import deque
from copy import deepcopy
from decimal import Decimal, ROUND_HALF_UP, localcontext
import hashlib
import heapq


def sync_crdt_document(replicas: list[list[dict]]) -> dict:
    unique = {}
    for replica in replicas:
        if not isinstance(replica, list):
            continue
        for raw in replica:
            if not isinstance(raw, dict):
                continue
            op_id = str(raw.get("op_id", "")).strip()
            key = str(raw.get("key", "")).strip()
            site = str(raw.get("site", "")).strip()
            kind = str(raw.get("type", "")).strip().upper()
            if not op_id or not key or kind not in ("PUT", "DEL"):
                continue
            raw_ts = raw.get("ts", 0)
            try:
                timestamp = 0 if isinstance(raw_ts, bool) else int(str(raw_ts).strip())
            except (TypeError, ValueError):
                timestamp = 0
            item = {"op_id": op_id, "site": site, "ts": timestamp, "key": key,
                    "type": kind, "value": raw.get("value")}
            old = unique.get(op_id)
            if old is None or (timestamp, site, op_id) < (old["ts"], old["site"], old["op_id"]):
                unique[op_id] = item
    ordered = sorted(unique.values(), key=lambda item: (item["ts"], item["site"], item["op_id"]))
    winners = {}
    counts = {}
    for item in ordered:
        key = item["key"]
        counts[key] = counts.get(key, 0) + 1
        old = winners.get(key)
        if old is None or (item["ts"], item["site"], item["op_id"]) > (old["ts"], old["site"], old["op_id"]):
            winners[key] = item
    state = {}
    tombstones = {}
    for key in sorted(winners):
        winner = winners[key]
        if winner["type"] == "PUT":
            state[key] = winner["value"]
        else:
            tombstones[key] = (winner["ts"], winner["site"])
    return {"state": state, "tombstones": tombstones, "applied_count": len(unique),
            "conflicts": sum(count - 1 for count in counts.values())}
