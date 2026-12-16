def merge_sensor_timeseries(
    readings: list[tuple[int, float]],
    origin_ms: int,
    bucket_ms: int,
    outlier_delta: float,
    max_gap_buckets: int,
) -> list[dict]:
    if bucket_ms <= 0:
        raise ValueError("bucket_ms must be positive")
    max_gap = max(0, max_gap_buckets)

    sanitized: list[tuple[int, float]] = []
    for item in readings:
        if len(item) != 2:
            continue
        ts = int(item[0])
        val = float(item[1])
        if val != val:
            continue
        sanitized.append((ts, val))
    if not sanitized:
        return []

    sanitized.sort(key=lambda x: x[0])
    deduped: list[tuple[int, float]] = []
    cur_ts = sanitized[0][0]
    acc = 0.0
    cnt = 0
    for ts, val in sanitized:
        if ts == cur_ts:
            acc += val
            cnt += 1
        else:
            deduped.append((cur_ts, acc / cnt))
            cur_ts = ts
            acc = val
            cnt = 1
    deduped.append((cur_ts, acc / cnt))

    cleaned: list[tuple[int, float]] = [deduped[0]]
    last_valid = deduped[0][1]
    for ts, val in deduped[1:]:
        if abs(val - last_valid) > outlier_delta:
            continue
        cleaned.append((ts, val))
        last_valid = val

    groups: dict[int, list[float]] = {}
    for ts, val in cleaned:
        b_idx = (ts - origin_ms) // bucket_ms
        if b_idx not in groups:
            groups[b_idx] = [val, 1]
        else:
            groups[b_idx][0] += val
            groups[b_idx][1] += 1

    buckets = {b_idx: (tot / c, int(c)) for b_idx, (tot, c) in groups.items()}
    keys = sorted(buckets.keys())
    timeline: list[dict] = []
    prev_idx = None
    prev_val = None

    for b_idx in keys:
        mean_val, c = buckets[b_idx]
        if prev_idx is not None and b_idx - prev_idx > 1:
            gap = b_idx - prev_idx - 1
            if gap <= max_gap:
                step = (mean_val - prev_val) / (gap + 1)
                for k in range(1, gap + 1):
                    gi = prev_idx + k
                    timeline.append({
                        "bucket_idx": gi,
                        "bucket_start": origin_ms + gi * bucket_ms,
                        "value": round(prev_val + step * k, 4),
                        "count": 0,
                        "interpolated": True,
                    })
            else:
                for k in range(1, gap + 1):
                    gi = prev_idx + k
                    timeline.append({
                        "bucket_idx": gi,
                        "bucket_start": origin_ms + gi * bucket_ms,
                        "value": None,
                        "count": 0,
                        "interpolated": False,
                    })
        timeline.append({
            "bucket_idx": b_idx,
            "bucket_start": origin_ms + b_idx * bucket_ms,
            "value": round(mean_val, 4),
            "count": c,
            "interpolated": False,
        })
        prev_idx = b_idx
        prev_val = mean_val

    return timeline
