class _TimeseriesCleaner:
    def __init__(self, origin_ms: int, bucket_ms: int, outlier_delta: float, max_gap_buckets: int):
        if bucket_ms <= 0:
            raise ValueError("bucket_ms must be positive")
        self.origin_ms = origin_ms
        self.bucket_ms = bucket_ms
        self.outlier_delta = outlier_delta
        self.max_gap_buckets = max(0, max_gap_buckets)

    def _dedup_sorted(self, readings: list[tuple[int, float]]) -> list[tuple[int, float]]:
        ordered = sorted(readings, key=lambda x: x[0])
        if not ordered:
            return []
        merged: list[tuple[int, float]] = []
        cur_ts = ordered[0][0]
        acc = 0.0
        cnt = 0
        for ts, val in ordered:
            if ts == cur_ts:
                acc += float(val)
                cnt += 1
            else:
                merged.append((cur_ts, acc / cnt))
                cur_ts = ts
                acc = float(val)
                cnt = 1
        merged.append((cur_ts, acc / cnt))
        return merged

    def _filter_outliers(self, points: list[tuple[int, float]]) -> list[tuple[int, float]]:
        # Single-pass filter into a NEW list. Removing in place while advancing
        # the index skipped the second of two consecutive outliers; here every
        # point is examined exactly once and a rejected point never advances
        # last_valid, so a spike chain is fully removed.
        kept: list[tuple[int, float]] = []
        if not points:
            return kept
        last_valid = points[0][1]
        kept.append(points[0])
        for ts, val in points[1:]:
            if abs(val - last_valid) > self.outlier_delta:
                continue
            kept.append((ts, val))
            last_valid = val
        return kept

    def _bucketize(self, points: list[tuple[int, float]]) -> dict[int, tuple[float, int]]:
        groups: dict[int, list[float]] = {}
        for ts, val in points:
            # True floor division: correct for ts < origin_ms (negative buckets).
            b_idx = (ts - self.origin_ms) // self.bucket_ms
            groups.setdefault(b_idx, [0.0, 0])
            groups[b_idx][0] += val
            groups[b_idx][1] += 1
        return {b: (t / c, c) for b, (t, c) in groups.items()}

    def _build_gap_entries(self, left_idx: int, left_val: float, right_idx: int, right_val: float) -> list[dict]:
        gap = right_idx - left_idx - 1
        entries: list[dict] = []
        if gap <= 0:
            return entries
        step = (right_val - left_val) / (gap + 1)
        for k in range(1, gap + 1):
            b_idx = left_idx + k
            start_ts = self.origin_ms + b_idx * self.bucket_ms
            if gap <= self.max_gap_buckets:
                val = round(left_val + step * k, 4)
                entries.append({
                    "bucket_idx": b_idx,
                    "bucket_start": start_ts,
                    "value": val,
                    "count": 0,
                    "interpolated": True,
                })
            else:
                entries.append({
                    "bucket_idx": b_idx,
                    "bucket_start": start_ts,
                    "value": None,
                    "count": 0,
                    "interpolated": False,
                })
        return entries

    def _normalize_inputs(self, readings: list[tuple[int, float]]) -> list[tuple[int, float]]:
        sanitized: list[tuple[int, float]] = []
        for item in readings:
            if len(item) != 2:
                continue
            ts = int(item[0])
            val = float(item[1])
            if val != val:
                continue
            sanitized.append((ts, val))
        return sanitized

    def _compute_quality_stats(self, timeline: list[dict]) -> dict:
        raw_count = 0
        interp_count = 0
        missing_count = 0
        min_val = None
        max_val = None
        for row in timeline:
            v = row["value"]
            if v is None:
                missing_count += 1
            else:
                if min_val is None or v < min_val:
                    min_val = v
                if max_val is None or v > max_val:
                    max_val = v
                if row["interpolated"]:
                    interp_count += 1
                else:
                    raw_count += 1
        return {
            "raw_buckets": raw_count,
            "interpolated_buckets": interp_count,
            "missing_buckets": missing_count,
            "min_val": min_val,
            "max_val": max_val,
        }

    def _assemble_timeline(self, buckets: dict[int, tuple[float, int]]) -> list[dict]:
        keys = sorted(buckets.keys())
        timeline: list[dict] = []
        prev_idx = None
        prev_val = None
        for b_idx in keys:
            mean_val, cnt = buckets[b_idx]
            if prev_idx is not None and b_idx - prev_idx > 1:
                timeline.extend(self._build_gap_entries(prev_idx, prev_val, b_idx, mean_val))
            timeline.append({
                "bucket_idx": b_idx,
                "bucket_start": self.origin_ms + b_idx * self.bucket_ms,
                "value": round(mean_val, 4),
                "count": cnt,
                "interpolated": False,
            })
            prev_idx = b_idx
            prev_val = mean_val
        return timeline


def merge_sensor_timeseries(
    readings: list[tuple[int, float]],
    origin_ms: int,
    bucket_ms: int,
    outlier_delta: float,
    max_gap_buckets: int,
) -> list[dict]:
    cleaner = _TimeseriesCleaner(origin_ms, bucket_ms, outlier_delta, max_gap_buckets)
    clean = cleaner._normalize_inputs(readings)
    if not clean:
        return []
    deduped = cleaner._dedup_sorted(clean)
    filtered = cleaner._filter_outliers(deduped)
    if not filtered:
        return []
    buckets = cleaner._bucketize(filtered)
    return cleaner._assemble_timeline(buckets)
