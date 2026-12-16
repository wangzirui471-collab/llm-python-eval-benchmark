import calendar
from datetime import datetime, timedelta, timezone


def _parse_cron_field(field: str, lo: int, hi: int, is_dow: bool = False) -> set[int]:
    res: set[int] = set()
    for part in field.split(","):
        if "/" in part:
            base, step_s = part.split("/", 1)
            step = int(step_s)
        else:
            base, step = part, 1
        if base == "*":
            a, b = lo, hi
        elif "-" in base:
            a_s, b_s = base.split("-", 1)
            a, b = int(a_s), int(b_s)
        else:
            a = b = int(base)
        for v in range(a, b + 1, step):
            if is_dow and v == 7:
                res.add(0)
            else:
                res.add(v)
    return res


def _parse_iso(s: str) -> datetime:
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def next_cron_occurrences(
    cron_expr: str,
    start_utc_iso: str,
    tz_rule: dict,
    count: int,
    spring_policy: str = "skip",
) -> list[str]:
    if count <= 0:
        return []
    f_min, f_hour, f_dom, f_mon, f_dow = cron_expr.strip().split()
    mins = sorted(_parse_cron_field(f_min, 0, 59))
    hours = sorted(_parse_cron_field(f_hour, 0, 23))
    doms = _parse_cron_field(f_dom, 1, 31)
    mons = _parse_cron_field(f_mon, 1, 12)
    dows = _parse_cron_field(f_dow, 0, 7, is_dow=True)
    dom_star = f_dom == "*"
    dow_star = f_dow == "*"

    start_utc = _parse_iso(start_utc_iso)
    base_off = timedelta(minutes=int(tz_rule["base_offset_min"]))
    dst_off = timedelta(minutes=int(tz_rule["dst_offset_min"]))
    spring_s = tz_rule.get("spring_utc")
    fall_s = tz_rule.get("fall_utc")
    has_dst = bool(spring_s and fall_s and spring_s != fall_s and dst_off != base_off)
    spring_utc = _parse_iso(spring_s) if has_dst else None
    fall_utc = _parse_iso(fall_s) if has_dst else None

    def utc_to_local(u: datetime) -> datetime:
        if has_dst and spring_utc <= u < fall_utc:
            return (u + dst_off).replace(tzinfo=None)
        return (u + base_off).replace(tzinfo=None)

    def local_to_utc(loc: datetime) -> tuple[str, datetime | None]:
        # Returns ("OK", utc_dt) or ("GAP", spring_utc)
        u_base = (loc - base_off).replace(tzinfo=timezone.utc)
        u_dst = (loc - dst_off).replace(tzinfo=timezone.utc)
        if not has_dst:
            return "OK", u_base
        in_dst = spring_utc <= u_dst < fall_utc
        in_base = not (spring_utc <= u_base < fall_utc)
        if in_dst and in_base:
            # Fall overlap: pick first occurrence (DST, fold=0)
            return "OK", u_dst
        if in_dst:
            return "OK", u_dst
        if in_base:
            return "OK", u_base
        # Spring gap
        return "GAP", spring_utc

    cur_local = utc_to_local(start_utc)
    cur_date = datetime(cur_local.year, cur_local.month, cur_local.day) - timedelta(days=1)
    end_year = cur_local.year + 40

    results: list[datetime] = []
    seen: set[datetime] = set()

    while cur_date.year <= end_year and len(results) < count:
        if cur_date.month not in mons:
            # jump to next month
            if cur_date.month == 12:
                cur_date = datetime(cur_date.year + 1, 1, 1)
            else:
                cur_date = datetime(cur_date.year, cur_date.month + 1, 1)
            continue

        cron_dow = (cur_date.weekday() + 1) % 7
        dom_ok = cur_date.day in doms
        dow_ok = cron_dow in dows
        day_ok = (dom_ok or dow_ok) if (not dom_star and not dow_star) else (dom_ok and dow_ok)

        if day_ok:
            for h in hours:
                for m in mins:
                    loc = datetime(cur_date.year, cur_date.month, cur_date.day, h, m)
                    kind, u_dt = local_to_utc(loc)
                    if kind == "GAP":
                        if spring_policy != "shift_forward":
                            continue
                    if u_dt > start_utc and u_dt not in seen:
                        seen.add(u_dt)
                        results.append(u_dt)
                        if len(results) >= count:
                            break
                if len(results) >= count:
                    break

        cur_date += timedelta(days=1)

    results.sort()
    return [dt.strftime("%Y-%m-%dT%H:%M:%SZ") for dt in results[:count]]
