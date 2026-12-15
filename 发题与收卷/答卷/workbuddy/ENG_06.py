from datetime import datetime, timedelta, timezone


def _parse_field(text, lo, hi, dow=False):
    text = text.strip()
    values = set()
    for part in text.split(","):
        part = part.strip()
        if not part:
            continue
        step = 1
        if "/" in part:
            part, s = part.split("/", 1)
            step = int(s)
            if step <= 0:
                step = 1
        if part == "*":
            start, end = lo, hi
        elif "-" in part:
            a, b = part.split("-", 1)
            start, end = int(a), int(b)
        else:
            start = end = int(part)
        v = start
        while v <= end:
            values.add(v)
            v += step
    if dow:
        normalized = set()
        for v in values:
            normalized.add(7 if v == 0 else v)  # Sunday 0 -> 7
        values = normalized
    return values


def _parse_iso(s):
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def _fmt(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def next_cron_occurrences(
    cron_expr: str,
    start_utc_iso: str,
    tz_rule: dict,
    count: int,
    spring_policy: str = "skip",
) -> list[str]:
    if count <= 0:
        return []
    parts = cron_expr.split()
    if len(parts) != 5:
        return []
    minutes = _parse_field(parts[0], 0, 59)
    hours = _parse_field(parts[1], 0, 23)
    doms = _parse_field(parts[2], 1, 31)
    months = _parse_field(parts[3], 1, 12)
    dows = _parse_field(parts[4], 0, 7, dow=True)  # Sunday=7
    dom_star = parts[2].strip() == "*"
    dow_star = parts[4].strip() == "*"

    base_off = int(tz_rule["base_offset_min"])
    dst_off = int(tz_rule["dst_offset_min"])
    spring = tz_rule.get("spring_utc")
    fall = tz_rule.get("fall_utc")
    spring_dt = _parse_iso(spring) if spring else None
    fall_dt = _parse_iso(fall) if fall else None
    has_dst = (
        spring_dt is not None and fall_dt is not None
        and spring_dt != fall_dt and dst_off != base_off
    )

    def offset_at(dt):
        if has_dst and spring_dt <= dt < fall_dt:
            return dst_off
        return base_off

    start = _parse_iso(start_utc_iso).replace(second=0, microsecond=0)
    end_limit = start + timedelta(days=40 * 366)
    results = []
    seen = set()
    gap = dst_off - base_off

    # Spring-forward missing local window boundaries (in local wall minutes).
    gap_local_start = spring_dt + timedelta(minutes=base_off) if has_dst else None
    gap_local_end = spring_dt + timedelta(minutes=dst_off) if has_dst else None
    spring_shift_added = False

    def local_cron_match(local_dt):
        if local_dt.month not in months:
            return False
        cron_dow = (local_dt.weekday() + 1) % 7  # Sunday=0
        dow_hit = (7 if cron_dow == 0 else cron_dow) in dows
        dom_hit = local_dt.day in doms
        if dom_star and dow_star:
            date_ok = True
        elif dom_star:
            date_ok = dow_hit
        elif dow_star:
            date_ok = dom_hit
        else:
            date_ok = dom_hit or dow_hit
        return date_ok

    # Iterate day by day over UTC. For the relevant local hours on each day,
    # check both possible offsets (handles DST overlap / gap deterministically).
    day = start.replace(hour=0, minute=0, second=0, microsecond=0)
    while day <= end_limit and len(results) < count:
        # Candidate local hours to consider for this UTC day; offsets may shift
        # the wall date by a day, so span a slightly wider hour set.
        for hh in range(24):
            if hh not in hours:
                continue
            for mm in sorted(minutes):
                local_dt = day + timedelta(hours=hh, minutes=mm)
                if not local_cron_match(local_dt):
                    continue
                # Spring-forward gap: this wall time does not exist in real time.
                # Handle it before offset validation (no UTC instant maps to it).
                if has_dst and gap_local_start <= local_dt < gap_local_end:
                    if spring_policy == "skip":
                        continue
                    if spring_policy == "shift_forward" and not spring_shift_added:
                        key = _fmt(spring_dt)
                        if key not in seen and spring_dt > start:
                            seen.add(key)
                            results.append(key)
                        spring_shift_added = True
                    continue
                # Solve local = utc + off => utc = local - off, for each offset.
                for off in ({base_off, dst_off} if has_dst else {base_off}):
                    utc_dt = local_dt - timedelta(minutes=off)
                    if utc_dt <= start or utc_dt >= end_limit:
                        continue
                    # The offset must actually be in effect at this UTC instant.
                    if offset_at(utc_dt) != off:
                        continue
                    # Fall overlap: a wall time occurs twice. Emit only the first
                    # pass (dst offset, fold=0); the base-offset second pass is
                    # detected because one gap earlier was still under DST.
                    if has_dst and off == base_off:
                        prev = utc_dt - timedelta(minutes=gap)
                        if offset_at(prev) == dst_off:
                            continue
                    key = _fmt(utc_dt)
                    if key not in seen:
                        seen.add(key)
                        results.append(key)
        day += timedelta(days=1)

    results.sort()
    return results[:count]
