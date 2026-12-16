from collections import OrderedDict


def run_sharded_lru_ttl_cache(
    num_shards: int,
    shard_capacity: int,
    default_ttl_ms: int,
    ops: list[dict],
) -> dict:
    shards: list[OrderedDict[str, tuple[object, int]]] = [OrderedDict() for _ in range(num_shards)]
    get_results: list = []
    hits = 0
    misses = 0
    evictions = 0
    expirations = 0

    def get_shard(key: str) -> OrderedDict[str, tuple[object, int]]:
        sid = sum(b * (idx + 1) for idx, b in enumerate(key.encode("utf-8"))) % num_shards
        return shards[sid]

    for op in ops:
        kind = op["op"]
        ts = int(op["ts"])
        if kind == "PURGE_EXPIRED":
            for sh in shards:
                dead = [k for k, (_, exp) in sh.items() if ts >= exp]
                for k in dead:
                    del sh[k]
                expirations += len(dead)
            continue

        key = op["key"]
        sh = get_shard(key)

        if kind == "GET":
            entry = sh.get(key)
            if entry is None:
                misses += 1
                get_results.append(None)
            else:
                val, exp = entry
                if ts >= exp:
                    del sh[key]
                    expirations += 1
                    misses += 1
                    get_results.append(None)
                else:
                    sh.move_to_end(key)
                    hits += 1
                    get_results.append(val)
        elif kind == "DEL":
            entry = sh.pop(key, None)
            if entry is not None and ts >= entry[1]:
                expirations += 1
        elif kind == "SET":
            existing = sh.get(key)
            if existing is not None and ts >= existing[1]:
                del sh[key]
                expirations += 1
                existing = None

            ttl = default_ttl_ms if op.get("ttl_ms") is None else int(op["ttl_ms"])
            if ttl <= 0 or shard_capacity <= 0:
                if existing is not None:
                    del sh[key]
                continue

            exp_at = ts + ttl
            if existing is not None:
                sh[key] = (op["value"], exp_at)
                sh.move_to_end(key)
            else:
                if len(sh) >= shard_capacity:
                    dead = [k for k, (_, exp) in sh.items() if ts >= exp]
                    for k in dead:
                        del sh[k]
                    expirations += len(dead)
                    if len(sh) >= shard_capacity:
                        sh.popitem(last=False)
                        evictions += 1
                sh[key] = (op["value"], exp_at)

    return {
        "get_results": get_results,
        "hits": hits,
        "misses": misses,
        "evictions": evictions,
        "expirations": expirations,
        "shard_sizes": [len(sh) for sh in shards],
    }
