from collections import OrderedDict


def _shard_id(key, num_shards):
    return sum(b * (idx + 1) for idx, b in enumerate(key.encode("utf-8"))) % num_shards


def run_sharded_lru_ttl_cache(
    num_shards: int,
    shard_capacity: int,
    default_ttl_ms: int,
    ops: list[dict],
) -> dict:
    n = max(1, int(num_shards))
    shards = [OrderedDict() for _ in range(n)]  # key -> (value, expires_at)
    get_results = []
    hits = misses = evictions = expirations = 0

    def expired(entry, ts):
        return ts >= entry[1]

    for op in ops:
        kind = op["op"]
        ts = op["ts"]

        if kind == "SET":
            key = op["key"]
            sid = _shard_id(key, n)
            od = shards[sid]
            ttl = default_ttl_ms if op.get("ttl_ms") is None else int(op["ttl_ms"])
            # Clean an expired residual of this key first.
            if key in od and expired(od[key], ts):
                del od[key]
                expirations += 1
            if ttl <= 0 or shard_capacity <= 0:
                # Remove an existing live key if present, then do not store.
                if key in od:
                    del od[key]
                continue
            expires_at = ts + ttl
            if key in od:
                # Refresh existing live entry, move to MRU, TTL not extended beyond new set.
                od[key] = (op["value"], expires_at)
                od.move_to_end(key)
                continue
            # New insertion: make room.
            if len(od) >= shard_capacity:
                # First purge ALL expired entries in this shard.
                for k in [k for k, v in od.items() if expired(v, ts)]:
                    del od[k]
                    expirations += 1
                if len(od) >= shard_capacity:
                    # Still full: evict exactly one LRU live entry.
                    od.popitem(last=False)
                    evictions += 1
            od[key] = (op["value"], expires_at)

        elif kind == "GET":
            key = op["key"]
            sid = _shard_id(key, n)
            od = shards[sid]
            entry = od.get(key)
            if entry is not None:
                if expired(entry, ts):
                    del od[key]
                    expirations += 1
                    misses += 1
                    get_results.append(None)
                else:
                    hits += 1
                    od.move_to_end(key)  # MRU, but TTL unchanged
                    get_results.append(entry[0])
            else:
                misses += 1
                get_results.append(None)

        elif kind == "DEL":
            key = op["key"]
            sid = _shard_id(key, n)
            od = shards[sid]
            entry = od.get(key)
            if entry is not None:
                if expired(entry, ts):
                    expirations += 1
                del od[key]

        elif kind == "PURGE_EXPIRED":
            for od in shards:
                for k in [k for k, v in od.items() if expired(v, ts)]:
                    del od[k]
                    expirations += 1

    return {
        "get_results": get_results,
        "hits": hits,
        "misses": misses,
        "evictions": evictions,
        "expirations": expirations,
        "shard_sizes": [len(od) for od in shards],
    }
