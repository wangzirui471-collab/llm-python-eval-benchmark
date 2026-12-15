from collections import OrderedDict


def run_sharded_lru_ttl_cache(num_shards: int, shard_capacity: int, default_ttl_ms: int, ops: list[dict]) -> dict:
    shards = [OrderedDict() for _ in range(num_shards)]
    get_results: list = []
    hits = 0
    misses = 0
    evictions = 0
    expirations = 0

    def shard_of(key: str) -> int:
        return sum(b * (idx + 1) for idx, b in enumerate(key.encode("utf-8"))) % num_shards

    for op in ops:
        kind = op["op"]
        ts = op["ts"]

        if kind == "PURGE_EXPIRED":
            for sh in shards:
                dead = [k for k, (_v, e) in sh.items() if ts >= e]
                for k in dead:
                    del sh[k]
                    expirations += 1
            continue

        key = op["key"]
        sh = shards[shard_of(key)]
        cur = sh.get(key)

        if kind == "SET":
            if cur is not None and ts >= cur[1]:
                del sh[key]
                expirations += 1
                cur = None

            ttl = default_ttl_ms if op.get("ttl_ms") is None else int(op["ttl_ms"])

            if ttl <= 0 or shard_capacity <= 0:
                if cur is not None:
                    del sh[key]
                continue

            if cur is not None:
                sh[key] = (op.get("value"), ts + ttl)
                sh.move_to_end(key)
                continue

            if len(sh) >= shard_capacity:
                dead = [k for k, (_v, e) in sh.items() if ts >= e]
                for k in dead:
                    del sh[k]
                    expirations += 1
                if len(sh) >= shard_capacity:
                    sh.popitem(last=False)
                    evictions += 1

            sh[key] = (op.get("value"), ts + ttl)

        elif kind == "GET":
            if cur is None:
                misses += 1
                get_results.append(None)
            elif ts >= cur[1]:
                del sh[key]
                expirations += 1
                misses += 1
                get_results.append(None)
            else:
                hits += 1
                sh.move_to_end(key)
                get_results.append(cur[0])

        elif kind == "DEL":
            if cur is None:
                pass
            elif ts >= cur[1]:
                del sh[key]
                expirations += 1
            else:
                del sh[key]

    return {
        "get_results": get_results,
        "hits": hits,
        "misses": misses,
        "evictions": evictions,
        "expirations": expirations,
        "shard_sizes": [len(sh) for sh in shards],
    }
