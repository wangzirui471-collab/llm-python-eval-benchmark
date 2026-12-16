from collections import OrderedDict


def run_sharded_lru_ttl_cache(num_shards: int, shard_capacity: int, default_ttl_ms: int, ops: list[dict]) -> dict:
    shards = [OrderedDict() for _ in range(num_shards)]
    get_results = []
    hits = 0
    misses = 0
    evictions = 0
    expirations = 0

    def shard_for(key):
        return sum(byte * (index + 1) for index, byte in enumerate(key.encode("utf-8"))) % num_shards

    for operation in ops:
        kind = operation["op"]
        timestamp = operation["ts"]
        if kind == "PURGE_EXPIRED":
            for shard in shards:
                for key in list(shard):
                    if timestamp >= shard[key][1]:
                        del shard[key]
                        expirations += 1
            continue
        key = operation["key"]
        shard = shards[shard_for(key)]
        if kind == "SET":
            if key in shard and timestamp >= shard[key][1]:
                del shard[key]
                expirations += 1
            ttl = default_ttl_ms if operation.get("ttl_ms") is None else int(operation["ttl_ms"])
            if ttl <= 0 or shard_capacity <= 0:
                shard.pop(key, None)
                continue
            if key in shard:
                shard[key] = (operation["value"], timestamp + ttl)
                shard.move_to_end(key)
                continue
            if len(shard) >= shard_capacity:
                for old_key in list(shard):
                    if timestamp >= shard[old_key][1]:
                        del shard[old_key]
                        expirations += 1
                if len(shard) >= shard_capacity:
                    shard.popitem(last=False)
                    evictions += 1
            shard[key] = (operation["value"], timestamp + ttl)
        elif kind == "GET":
            if key not in shard:
                misses += 1
                get_results.append(None)
            elif timestamp >= shard[key][1]:
                del shard[key]
                expirations += 1
                misses += 1
                get_results.append(None)
            else:
                hits += 1
                value = shard[key][0]
                shard.move_to_end(key)
                get_results.append(value)
        elif kind == "DEL":
            if key in shard:
                if timestamp >= shard[key][1]:
                    expirations += 1
                del shard[key]
    return {
        "get_results": get_results,
        "hits": hits,
        "misses": misses,
        "evictions": evictions,
        "expirations": expirations,
        "shard_sizes": [len(shard) for shard in shards],
    }
