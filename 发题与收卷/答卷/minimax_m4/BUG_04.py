class _TimeseriesCleaner:
    def __init__(self, origin_ms: int, bucket_ms: int, outlier_delta: float, max_gap_buckets: int):
        if bucket_ms <= 0:
            raise ValueError("bucket_ms must be positive")
        self.origin_ms = origin_ms
        self.bucket_ms = bucket_ms
        self.outlier_delta = outlier_delta
        self.max_gap_buckets = max(0, max_gap_buckets)

    def _normalize_inputs(self, readings: list) -> list:
        sanitized: list = []
        for item in readings or []:
            try:
                if len(item) != 2:
                    continue
            except TypeError:
                continue
            try:
                ts = int(item[0])
                val = float(item[1])
            except (TypeError, ValueError):
                continue
            if val != val:
                continue
            if val in (float("inf"), float("-inf")):
                continue
            sanitized.append((ts, val))
        return sanitized

    def _dedup_sorted(self, readings: list) -> list:
        ordered = sorted(readings, key=lambda x: x[0])
        merged: list = []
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

    def _filter_outliers(self, points: list) -> list:
        """缺陷 1 修复：不原地 del + 自增下标，改为构建新序列。

        原实现删除元素后继续 idx += 1，导致紧跟其后的第二个离群点被跳过漏删。
        这里按时间从左到右单向阶跃过滤，last_valid 只在保留点更新。
        """
        if len(points) <= 1:
            return list(points)
        kept: list = [points[0]]
        last_valid = points[0][1]
        for ts, val in points[1:]:
            if abs(val - last_valid) > self.outlier_delta:
                continue
            kept.append((ts, val))
            last_valid = val
        return kept

    def _bucketize(self, points: list) -> dict:
        groups: dict = {}
        for ts, val in points:
            # 缺陷 2a 修复：必须使用数学向下取整的整数除法，
            # 负时间戳（ts < origin_ms）也要向负无穷取整，禁止 int() 向零截断。
            b_idx = (ts - self.origin_ms) // self.bucket_ms
            if b_idx not in groups:
                groups[b_idx] = [val, 1]
            else:
                groups[b_idx][0] += val
                groups[b_idx][1] += 1
        buckets: dict = {}
        for b_idx, (total_v, cnt) in groups.items():
            buckets[b_idx] = (total_v / cnt, cnt)
        return buckets

    def _build_gap_entries(self, left_idx: int, left_val: float, right_idx: int, right_val: float) -> list:
        gap = right_idx - left_idx - 1
        entries: list = []
        if gap <= 0:
            return entries
        # 缺陷 2b 修复：是否允许插值由整段 gap 长度决定（gap <= max_gap_buckets），
        # 而非按空桶序号 k 逐个判断，否则长断档的前若干个桶会被错误造值。
        allow_interp = gap <= self.max_gap_buckets
        step = (right_val - left_val) / (gap + 1)
        for k in range(1, gap + 1):
            b_idx = left_idx + k
            start_ts = self.origin_ms + b_idx * self.bucket_ms
            if allow_interp:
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

    def _compute_quality_stats(self, timeline: list) -> dict:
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

    def _assemble_timeline(self, buckets: dict) -> list:
        keys = sorted(buckets.keys())
        timeline: list = []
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
        self._last_stats = self._compute_quality_stats(timeline)
        return timeline

    def run(self, readings: list) -> list:
        sanitized = self._normalize_inputs(readings)
        if not sanitized:
            self._last_stats = self._compute_quality_stats([])
            return []
        deduped = self._dedup_sorted(sanitized)
        cleaned = self._filter_outliers(deduped)
        if not cleaned:
            self._last_stats = self._compute_quality_stats([])
            return []
        buckets = self._bucketize(cleaned)
        return self._assemble_timeline(buckets)


def merge_sensor_timeseries(
    readings: list,
    origin_ms: int,
    bucket_ms: int,
    outlier_delta: float,
    max_gap_buckets: int,
) -> list:
    cleaner = _TimeseriesCleaner(origin_ms, bucket_ms, outlier_delta, max_gap_buckets)
    return cleaner.run(readings)
