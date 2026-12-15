from collections import OrderedDict


def run_sharded_lru_ttl_cache(
    num_shards: int,
    shard_capacity: int,
    default_ttl_ms: int,
    ops: list[dict],
) -> dict:
    shards = [OrderedDict() for _ in range(max(1, num_shards))]
    get_results = []
    hits = misses = evictions = expirations = 0

    def shard_of(key: str) -> int:
        return sum(b * (idx + 1) for idx, b in enumerate(key.encode("utf-8"))) % num_shards

    for op in ops:
        kind = op.get("op")
        ts = op["ts"]
        if kind == "PURGE_EXPIRED":
            for sh in shards:
                for k in [k for k, (v, exp) in sh.items() if ts >= exp]:
                    del sh[k]
                    expirations += 1
            continue
        key = op["key"]
        sh = shards[shard_of(key)]
        entry = sh.get(key)
        alive = entry is not None and ts < entry[1]
        if entry is not None and not alive:
            del sh[key]
            expirations += 1
            entry = None
            alive = False
        if kind == "GET":
            if alive:
                hits += 1
                sh.move_to_end(key)
                get_results.append(entry[0])
            else:
                misses += 1
                get_results.append(None)
        elif kind == "DEL":
            if alive:
                del sh[key]
        elif kind == "SET":
            ttl = default_ttl_ms if op.get("ttl_ms") is None else int(op["ttl_ms"])
            if ttl <= 0 or shard_capacity <= 0:
                if alive:
                    del sh[key]
                continue
            if alive:
                sh[key] = (op.get("value"), ts + ttl)
                sh.move_to_end(key)
                continue
            if len(sh) >= shard_capacity:
                for k in [k for k, (v, exp) in sh.items() if ts >= exp]:
                    del sh[k]
                    expirations += 1
                if len(sh) >= shard_capacity:
                    sh.popitem(last=False)
                    evictions += 1
            sh[key] = (op.get("value"), ts + ttl)
    return {
        "get_results": get_results,
        "hits": hits,
        "misses": misses,
        "evictions": evictions,
        "expirations": expirations,
        "shard_sizes": [len(sh) for sh in shards],
    }
