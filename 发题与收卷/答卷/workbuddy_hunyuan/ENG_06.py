from datetime import datetime, timedelta


_FMT = "%Y-%m-%dT%H:%M:%SZ"


def _parse_utc(s: str) -> datetime:
    return datetime.strptime(s, _FMT)


def _field(spec: str, lo: int, hi: int) -> set[int]:
    out = set()
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        step = 1
        if "/" in part:
            base, st = part.split("/", 1)
            step = int(st)
            if base == "*":
                a, b = lo, hi
            elif "-" in base:
                a, b = (int(x) for x in base.split("-", 1))
            else:
                a, b = int(base), hi
        elif part == "*":
            a, b = lo, hi
        elif "-" in part:
            a, b = (int(x) for x in part.split("-", 1))
        else:
            a = b = int(part)
        if step > 0:
            for v in range(a, b + 1, step):
                if lo <= v <= hi:
                    out.add(v)
    return out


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
    minutes = _field(parts[0], 0, 59)
    hours = _field(parts[1], 0, 23)
    doms = _field(parts[2], 1, 31)
    months = _field(parts[3], 1, 12)
    dows = _field(parts[4], 0, 7)
    if 7 in dows:
        dows.discard(7)
        dows.add(0)
    dom_star = parts[2].strip() == "*"
    dow_star = parts[4].strip() == "*"
    or_mode = not dom_star and not dow_star

    base = int(tz_rule.get("base_offset_min", 0))
    dst = int(tz_rule.get("dst_offset_min", 0))
    spring_s = tz_rule.get("spring_utc")
    fall_s = tz_rule.get("fall_utc")
    spring = _parse_utc(spring_s) if spring_s else None
    fall = _parse_utc(fall_s) if fall_s else None
    has_dst = bool(spring and fall and spring < fall and dst > base)

    def actual_offset(u: datetime) -> int:
        if has_dst and spring <= u < fall:
            return dst
        return base

    offsets = sorted({base, dst}) if has_dst else [base]
    max_off = max(offsets)
    start = _parse_utc(start_utc_iso)
    gap_lo = spring + timedelta(minutes=base) if has_dst else None
    gap_hi = spring + timedelta(minutes=dst) if has_dst else None
    ov_lo = fall + timedelta(minutes=base) if has_dst else None
    ov_hi = fall + timedelta(minutes=dst) if has_dst else None

    def date_ok(d) -> bool:
        if d.month not in months:
            return False
        dm = d.day in doms
        dw = ((d.weekday() + 1) % 7) in dows
        return (dm or dw) if or_mode else (dm and dw)

    cand: set[datetime] = set()
    d = (start + timedelta(minutes=max_off)).date() - timedelta(days=2)
    horizon = (start + timedelta(days=366 * 40)).date() + timedelta(days=2)
    while d <= horizon:
        if date_ok(d):
            for h in sorted(hours):
                for mi in sorted(minutes):
                    L = datetime(d.year, d.month, d.day, h, mi)
                    for off in offsets:
                        u = L - timedelta(minutes=off)
                        if actual_offset(u) != off:
                            continue
                        if has_dst and ov_lo <= L < ov_hi and off == base:
                            continue
                        if u > start:
                            cand.add(u)
                    if spring_policy == "shift_forward" and has_dst and gap_lo <= L < gap_hi:
                        if spring > start:
                            cand.add(spring)
        if len(cand) >= count:
            ordered = sorted(cand)
            cutoff = ordered[count - 1]
            if datetime(d.year, d.month, d.day) - timedelta(minutes=max_off) > cutoff:
                break
        d += timedelta(days=1)

    result = sorted(cand)[:count]
    return [u.strftime(_FMT) for u in result]
