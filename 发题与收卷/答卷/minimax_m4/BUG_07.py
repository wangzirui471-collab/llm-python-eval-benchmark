def _parse_ts(raw_ts) -> int:
    if isinstance(raw_ts, bool):
        return 0
    if isinstance(raw_ts, int):
        return raw_ts
    if isinstance(raw_ts, float):
        return int(raw_ts)
    s = str(raw_ts).strip()
    if not s:
        return 0
    try:
        return int(s)
    except ValueError:
        try:
            return int(float(s))
        except ValueError:
            return 0


class _LegacyReplicaMerger:
    def __init__(self):
        self.seen_ops = {}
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
        ts_num = _parse_ts(raw_op.get("ts", 0))
        return {
            "op_id": op_id,
            "site": site,
            "ts_num": ts_num,
            "key": key,
            "type": op_type,
            "value": raw_op.get("value"),
        }

    @staticmethod
    def _order_key(item):
        # 缺陷修复：全序键必须使用 int(ts)，严禁用数字字符串比较（"9" > "100" 会破坏顺序）
        return (item["ts_num"], item["site"], item["op_id"])

    @staticmethod
    def _dedup_tiebreak(item):
        # 同 op_id 重复出现但内容不一致时，用确定性规则取一条，保证输出与输入顺序无关
        return (
            item["ts_num"],
            item["site"],
            item["key"],
            item["type"],
            repr(item["value"]),
        )

    def _record_metadata(self, item) -> bool:
        op_id = item["op_id"]
        prev = self.seen_ops.get(op_id)
        if prev is not None:
            if self._dedup_tiebreak(item) > self._dedup_tiebreak(prev):
                self.seen_ops[op_id] = item
            return False
        self.seen_ops[op_id] = item
        return True

    def ingest_replica(self, entries):
        if not entries:
            return
        for raw in entries:
            item = self._normalize_entry(raw)
            if item is None:
                continue
            self._record_metadata(item)

    def _count_conflicts(self):
        total = 0
        for _k, cnt in self.key_op_counts.items():
            if cnt > 1:
                total += cnt - 1
        return total

    def finalize(self):
        # 缺陷修复：不再按到达顺序增量 apply（那样结果依赖 replicas 顺序且会让迟到旧 PUT
        # 复活已删除键），改为先去重，再对每个 key 取全局最大偏序的获胜操作。
        per_key = {}
        for op_id in sorted(self.seen_ops.keys()):
            item = self.seen_ops[op_id]
            k = item["key"]
            self.key_op_counts[k] = self.key_op_counts.get(k, 0) + 1
            self.audit_stream.append((k, op_id))
            cur = per_key.get(k)
            if cur is None or self._order_key(item) > self._order_key(cur):
                per_key[k] = item

        active_state = {}
        tombstone_index = {}
        for k, win in per_key.items():
            if win["type"] == "PUT":
                active_state[k] = win["value"]
            else:
                tombstone_index[k] = (win["ts_num"], win["site"])

        sorted_state = {k: active_state[k] for k in sorted(active_state)}
        sorted_tombs = {k: tombstone_index[k] for k in sorted(tombstone_index)}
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


def sync_crdt_document(replicas: list) -> dict:
    matrix = _validate_replica_matrix(replicas)
    merger = _LegacyReplicaMerger()
    for replica_ops in matrix:
        merger.ingest_replica(replica_ops)
    return merger.finalize()
