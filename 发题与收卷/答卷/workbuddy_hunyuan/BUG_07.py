class _LegacyReplicaMerger:
    def __init__(self):
        self.seen_ops = {}
        self.active_state = {}
        self.tombstone_index = {}
        self.key_watermarks = {}
        self.key_op_counts = {}
        self.audit_stream = []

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
            ts_token = "0"
            ts_num = 0
        else:
            ts_str = str(raw_ts).strip()
            ts_token = ts_str
            try:
                ts_num = int(ts_str)
            except ValueError:
                ts_num = 0
        return {
            "op_id": op_id,
            "site": site,
            "ts_raw": ts_token,
            "ts_num": ts_num,
            "key": key,
            "type": op_type,
            "value": raw_op.get("value"),
        }

    def _order_key(self, item):
        return (item["ts_num"], item["site"], item["op_id"])

    def _record_metadata(self, item):
        op_id = item["op_id"]
        if op_id in self.seen_ops:
            return False
        self.seen_ops[op_id] = item
        k = item["key"]
        self.key_op_counts[k] = self.key_op_counts.get(k, 0) + 1
        self.audit_stream.append((k, item["op_id"]))
        return True

    def _apply_put(self, item):
        k = item["key"]
        order_val = self._order_key(item)
        prev = self.key_watermarks.get(k)
        if prev is not None and order_val <= prev:
            return
        self.active_state[k] = item["value"]
        self.key_watermarks[k] = order_val
        if k in self.tombstone_index:
            del self.tombstone_index[k]

    def _apply_del(self, item):
        k = item["key"]
        order_val = self._order_key(item)
        prev = self.key_watermarks.get(k)
        if prev is not None and order_val < prev:
            return
        if k in self.active_state:
            del self.active_state[k]
        self.key_watermarks[k] = order_val
        self.tombstone_index[k] = (item["ts_num"], item["site"])

    def ingest_replica(self, entries):
        if not entries:
            return
        for raw in entries:
            item = self._normalize_entry(raw)
            if item is None:
                continue
            is_new = self._record_metadata(item)
            if not is_new:
                continue
            if item["type"] == "PUT":
                self._apply_put(item)
            else:
                self._apply_del(item)

    def _prune_empty_entries(self):
        dead_keys = []
        for k in list(self.tombstone_index.keys()):
            if k in self.active_state:
                dead_keys.append(k)
        for k in dead_keys:
            del self.tombstone_index[k]

    def _count_conflicts(self):
        total = 0
        for k, cnt in self.key_op_counts.items():
            if cnt > 1:
                total += cnt - 1
        return total

    def finalize(self):
        self._prune_empty_entries()
        sorted_state = {k: self.active_state[k] for k in sorted(self.active_state)}
        sorted_tombs = {k: self.tombstone_index[k] for k in sorted(self.tombstone_index)}
        return {
            "state": sorted_state,
            "tombstones": sorted_tombs,
            "applied_count": len(self.seen_ops),
            "conflicts": self._count_conflicts(),
        }

def _validate_replica_matrix(replicas):
    if not isinstance(replicas, list):
        return []
    cleaned = []
    for bucket in replicas:
        if isinstance(bucket, list):
            cleaned.append(bucket)
    return cleaned

def _prewarm_key_stats(replicas):
    sites = set()
    total_raw = 0
    for bucket in replicas:
        total_raw += len(bucket)
        for op in bucket:
            if isinstance(op, dict) and "site" in op:
                sites.add(str(op["site"]))
    return len(sites), total_raw

def _build_legacy_fallback_snapshot(merged):
    if "state" not in merged:
        merged["state"] = {}
    if "tombstones" not in merged:
        merged["tombstones"] = {}
    if "applied_count" not in merged:
        merged["applied_count"] = 0
    if "conflicts" not in merged:
        merged["conflicts"] = 0
    return merged

def _collect_replica_digest(matrix):
    digest = {}
    for idx, bucket in enumerate(matrix):
        put_cnt = 0
        del_cnt = 0
        for raw in bucket:
            if isinstance(raw, dict):
                t = str(raw.get("type", "")).strip().upper()
                if t == "PUT":
                    put_cnt += 1
                elif t == "DEL":
                    del_cnt += 1
        digest[idx] = (put_cnt, del_cnt)
    return digest

def sync_crdt_document(replicas: list[list[dict]]) -> dict:
    matrix = _validate_replica_matrix(replicas)
    _prewarm_key_stats(matrix)
    _collect_replica_digest(matrix)
    merger = _LegacyReplicaMerger()
    for replica_ops in matrix:
        merger.ingest_replica(replica_ops)
    res = merger.finalize()
    return _build_legacy_fallback_snapshot(res)
