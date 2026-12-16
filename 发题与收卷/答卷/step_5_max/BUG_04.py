from collections import deque
from copy import deepcopy
from decimal import Decimal, ROUND_HALF_UP, localcontext
import hashlib
import heapq


def merge_sensor_timeseries(readings: list[tuple[int, float]], origin_ms: int,
                            bucket_ms: int, outlier_delta: float,
                            max_gap_buckets: int) -> list[dict]:
    if bucket_ms <= 0:
        raise ValueError("bucket_ms must be positive")
    sanitized = []
    for item in readings:
        if len(item) != 2:
            continue
        timestamp, value = int(item[0]), float(item[1])
        if value == value:  # discard NaN
            sanitized.append((timestamp, value))
    if not sanitized:
        return []
    sanitized.sort(key=lambda item: item[0])
    deduped = []
    index = 0
    while index < len(sanitized):
        end = index + 1
        total = sanitized[index][1]
        while end < len(sanitized) and sanitized[end][0] == sanitized[index][0]:
            total += sanitized[end][1]
            end += 1
        deduped.append((sanitized[index][0], total / (end - index)))
        index = end
    cleaned = [deduped[0]]
    last_valid = deduped[0][1]
    for timestamp, value in deduped[1:]:
        if abs(value - last_valid) > outlier_delta:
            continue
        cleaned.append((timestamp, value))
        last_valid = value
    groups = {}
    for timestamp, value in cleaned:
        bucket = (timestamp - origin_ms) // bucket_ms
        total, count = groups.get(bucket, (0.0, 0))
        groups[bucket] = (total + value, count + 1)
    buckets = {bucket: (total / count, count) for bucket, (total, count) in groups.items()}
    keys = sorted(buckets)
    output = []
    max_gap = max(0, max_gap_buckets)
    for position, bucket in enumerate(keys):
        if position:
            previous = keys[position - 1]
            gap = bucket - previous - 1
            left_value = buckets[previous][0]
            right_value = buckets[bucket][0]
            for step in range(1, gap + 1):
                interpolate = gap <= max_gap
                value = (round(left_value + (right_value - left_value) * step / (gap + 1), 4)
                         if interpolate else None)
                output.append({"bucket_idx": previous + step,
                               "bucket_start": origin_ms + (previous + step) * bucket_ms,
                               "value": value, "count": 0, "interpolated": interpolate})
        value, count = buckets[bucket]
        output.append({"bucket_idx": bucket, "bucket_start": origin_ms + bucket * bucket_ms,
                       "value": round(value, 4), "count": count, "interpolated": False})
    return output
