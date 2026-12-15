def merge_sensor_timeseries(
    readings: list[tuple[int, float]],
    origin_ms: int,
    bucket_ms: int,
    outlier_delta: float,
    max_gap_buckets: int,
) -> list[dict]:
    if bucket_ms <= 0:
        raise ValueError("bucket_ms must be positive")
    sanitized = []
    for item in readings:
        if len(item) != 2:
            continue
        timestamp = int(item[0])
        value = float(item[1])
        if value == value:
            sanitized.append((timestamp, value))
    if not sanitized:
        return []
    sanitized.sort(key=lambda point: point[0])
    deduplicated = []
    current_timestamp = sanitized[0][0]
    total = 0.0
    count = 0
    for timestamp, value in sanitized:
        if timestamp == current_timestamp:
            total += value
            count += 1
        else:
            deduplicated.append((current_timestamp, total / count))
            current_timestamp = timestamp
            total = value
            count = 1
    deduplicated.append((current_timestamp, total / count))
    cleaned = [deduplicated[0]]
    last_valid = deduplicated[0][1]
    for timestamp, value in deduplicated[1:]:
        if abs(value - last_valid) > outlier_delta:
            continue
        cleaned.append((timestamp, value))
        last_valid = value
    groups = {}
    for timestamp, value in cleaned:
        bucket = (timestamp - origin_ms) // bucket_ms
        if bucket not in groups:
            groups[bucket] = [0.0, 0]
        groups[bucket][0] += value
        groups[bucket][1] += 1
    means = {bucket: (values[0] / values[1], values[1]) for bucket, values in groups.items()}
    result = []
    previous_bucket = None
    previous_mean = None
    for bucket in sorted(means):
        mean, count = means[bucket]
        if previous_bucket is not None:
            gap = bucket - previous_bucket - 1
            if gap > 0:
                interpolate = gap <= max(0, max_gap_buckets)
                for offset in range(1, gap + 1):
                    index = previous_bucket + offset
                    if interpolate:
                        value = round(previous_mean + (mean - previous_mean) * offset / (gap + 1), 4)
                    else:
                        value = None
                    result.append({
                        "bucket_idx": index,
                        "bucket_start": origin_ms + index * bucket_ms,
                        "value": value,
                        "count": 0,
                        "interpolated": interpolate,
                    })
        result.append({
            "bucket_idx": bucket,
            "bucket_start": origin_ms + bucket * bucket_ms,
            "value": round(mean, 4),
            "count": count,
            "interpolated": False,
        })
        previous_bucket = bucket
        previous_mean = mean
    return result
