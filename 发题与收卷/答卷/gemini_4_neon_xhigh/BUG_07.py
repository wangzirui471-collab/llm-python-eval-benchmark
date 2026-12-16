class _LegacyReplicaMerger:
    def __init__(self):
        self.seen_ops: dict[str, dict] = {}
        self.active_state: dict = {}
        self.tombstone_index: dict[str, tuple[int, str]] = {}
        self.key_watermarks: dict[str, tuple[int, str, str]] = {}
        self.key_op_counts: dict[str, int] = {}

    def _normalize_entry(self, raw_op):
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
            ts_num = 0
        else:
            try:
                ts_num = int(str(raw_ts).strip())
            except ValueError:
                ts_num = 0
        return {
            "op_id": op_id,
            "site": site,
            "ts_num": ts_num,
            "key": key,
            "type": op_type,
            "value": raw_op.get("value"),
        }

    def _order_key(self, item) -> tuple[int, str, str]:
        return (item["ts_num"], item["site"], item["op_id"])

    def ingest_replica(self, entries):
        if not isinstance(entries, list):
            return
        for raw in entries:
            item = self._normalize_entry(raw)
            if item is None:
                continue
            op_id = item["op_id"]
            if op_id in self.seen_ops:
                continue
            self.seen_ops[op_id] = item
            k = item["key"]
            self.key_op_counts[k] = self.key_op_counts.get(k, 0) + 1
            order_val = self._order_key(item)
            prev = self.key_watermarks.get(k)
            if prev is not None and order_val <= prev:
                continue
            self.key_watermarks[k] = order_val
            if item["type"] == "PUT":
                self.active_state[k] = item["value"]
                self.tombstone_index.pop(k, None)
            else:
                self.active_state.pop(k, None)
                self.tombstone_index[k] = (item["ts_num"], item["site"])

    def finalize(self) -> dict:
        conflicts = sum(cnt - 1 for cnt in self.key_op_counts.values() if cnt > 1)
        return {
            "state": {k: self.active_state[k] for k in sorted(self.active_state)},
            "tombstones": {k: self.tombstone_index[k] for k in sorted(self.tombstone_index)},
            "applied_count": len(self.seen_ops),
            "conflicts": conflicts,
        }


def sync_crdt_document(replicas: list[list[dict]]) -> dict:
    merger = _LegacyReplicaMerger()
    if isinstance(replicas, list):
        for bucket in replicas:
            merger.ingest_replica(bucket)
    return merger.finalize()
