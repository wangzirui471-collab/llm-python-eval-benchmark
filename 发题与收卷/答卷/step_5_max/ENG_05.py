from collections import OrderedDict, deque
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import ast
import bisect
import csv
import io
import math
import re
import struct
import zlib


def run_sharded_lru_ttl_cache(num_shards: int, shard_capacity: int, default_ttl_ms: int,
                              ops: list[dict]) -> dict:
    if num_shards <= 0:
        raise ValueError("num_shards must be positive")
    shards = [OrderedDict() for _ in range(num_shards)]
    hits = misses = evictions = expirations = 0
    get_results = []

    def shard_for(key):
        return sum(byte * (index + 1) for index, byte in enumerate(key.encode("utf-8"))) % num_shards

    def remove_if_expired(shard, key, timestamp):
        entry = shard.get(key)
        if entry is not None and timestamp >= entry[1]:
            del shard[key]
            expirations += 1
            return True
        return False

    for op in ops:
        kind = op.get("op")
        timestamp = int(op["ts"])
        if kind == "PURGE_EXPIRED":
            for shard in shards:
                expired = [key for key, (_, expires) in shard.items() if timestamp >= expires]
                for key in expired:
                    del shard[key]
                expirations += len(expired)
            continue
        key = op["key"]
        shard = shards[shard_for(key)]
        existed = remove_if_expired(shard, key, timestamp)
        if kind == "SET":
            ttl = default_ttl_ms if op.get("ttl_ms") is None else int(op["ttl_ms"])
            if ttl <= 0 or shard_capacity <= 0:
                shard.pop(key, None)
                continue
            if key in shard:
                shard[key] = (op.get("value"), timestamp + ttl)
                shard.move_to_end(key)
            else:
                if len(shard) >= shard_capacity:
                    expired = [candidate for candidate, (_, expires) in shard.items()
                               if timestamp >= expires]
                    for candidate in expired:
                        del shard[candidate]
                    expirations += len(expired)
                    if len(shard) >= shard_capacity:
                        shard.popitem(last=False)
                        evictions += 1
                shard[key] = (op.get("value"), timestamp + ttl)
        elif kind == "GET":
            entry = shard.get(key)
            if entry is None:
                misses += 1
                get_results.append(None)
            else:
                hits += 1
                shard.move_to_end(key)
                get_results.append(entry[0])
        elif kind == "DEL":
            shard.pop(key, None)
    return {"get_results": get_results, "hits": hits, "misses": misses,
            "evictions": evictions, "expirations": expirations,
            "shard_sizes": [len(shard) for shard in shards]}
