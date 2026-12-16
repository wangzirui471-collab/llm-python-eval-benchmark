def _normalize_entry(raw_op):
    if not isinstance(raw_op, dict):
        return None
    op_id = str(raw_op.get("op_id", "")).strip()
    key = str(raw_op.get("key", "")).strip()
    site = str(raw_op.get("site", "")).strip()
    op_type = str(raw_op.get("type", "")).strip().upper()
    if not op_id or not key or op_type not in ("PUT", "DEL"):
        return None
    raw_ts = raw_op.get("ts", 0)
    if isinstance(raw_ts, bool):
        timestamp = 0
    else:
        try:
            timestamp = int(str(raw_ts).strip())
        except ValueError:
            timestamp = 0
    return {
        "op_id": op_id,
        "site": site,
        "ts": timestamp,
        "key": key,
        "type": op_type,
        "value": raw_op.get("value"),
    }


def sync_crdt_document(replicas: list[list[dict]]) -> dict:
    unique = {}
    if not isinstance(replicas, list):
        replicas = []
    for replica in replicas:
        if not isinstance(replica, list):
            continue
        for raw_op in replica:
            operation = _normalize_entry(raw_op)
            if operation is None:
                continue
            op_id = operation["op_id"]
            candidate = (
                operation["ts"], operation["site"], operation["op_id"],
                operation["key"], operation["type"], repr(operation["value"]),
            )
            if op_id not in unique or candidate < unique[op_id][0]:
                unique[op_id] = (candidate, operation)
    by_key = {}
    for _, operation in unique.values():
        by_key.setdefault(operation["key"], []).append(operation)
    state = {}
    tombstones = {}
    conflicts = 0
    for key, operations in by_key.items():
        conflicts += len(operations) - 1
        winner = max(operations, key=lambda op: (op["ts"], op["site"], op["op_id"]))
        if winner["type"] == "PUT":
            state[key] = winner["value"]
        else:
            tombstones[key] = (winner["ts"], winner["site"])
    return {
        "state": {key: state[key] for key in sorted(state)},
        "tombstones": {key: tombstones[key] for key in sorted(tombstones)},
        "applied_count": len(unique),
        "conflicts": conflicts,
    }
