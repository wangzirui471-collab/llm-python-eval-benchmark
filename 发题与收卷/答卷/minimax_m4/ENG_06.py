import datetime


def _parse_iso(s: str) -> datetime.datetime:
    return datetime.datetime(int(s[0:4]), int(s[5:7]), int(s[8:10]),
                             int(s[11:13]), int(s[14:16]), int(s[17:19]))


def _fmt(dt: datetime.datetime) -> str:
    return "%04d-%02d-%02dT%02d:%02d:%02dZ" % (dt.year, dt.month, dt.day,
                                               dt.hour, dt.minute, dt.second)


def _parse_field(spec: str, lo: int, hi: int) -> set:
    vals = set()
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        step = 1
        if "/" in part:
            base, st = part.split("/", 1)
            step = int(st)
        else:
            base = part
        if base == "*":
            a, b = lo, hi
        elif "-" in base:
            a_s, b_s = base.split("-", 1)
            a, b = int(a_s), int(b_s)
        else:
            a = b = int(base)
        if step <= 0:
            continue
        v = a
        while v <= b:
            vals.add(v)
            v += step
    return vals


def next_cron_occurrences(cron_expr: str, start_utc_iso: str, tz_rule: dict,
                          count: int, spring_policy: str = "skip") -> list[str]:
    if count <= 0:
        return []

    parts = cron_expr.split()
    if len(parts) != 5:
        return []
    f_min, f_hour, f_dom, f_mon, f_dow = parts

    minutes = _parse_field(f_min, 0, 59)
    hours = _parse_field(f_hour, 0, 23)
    doms = _parse_field(f_dom, 1, 31)
    months = _parse_field(f_mon, 1, 12)
    dows_raw = _parse_field(f_dow, 0, 7)
    dows = {(d % 7) for d in dows_raw}

    dom_star = (f_dom.strip() == "*")
    dow_star = (f_dow.strip() == "*")
    or_mode = (not dom_star) and (not dow_star)

    base_off = int(tz_rule.get("base_offset_min", 0))
    dst_off = int(tz_rule.get("dst_offset_min", 0))
    spring_s = tz_rule.get("spring_utc")
    fall_s = tz_rule.get("fall_utc")

    has_dst = (spring_s is not None and fall_s is not None
               and spring_s != fall_s and dst_off != base_off)
    spring_dt = _parse_iso(spring_s) if has_dst else None
    fall_dt = _parse_iso(fall_s) if has_dst else None

    def is_dst(t: datetime.datetime) -> bool:
        return spring_dt <= t < fall_dt

    start_dt = _parse_iso(start_utc_iso)

    min_list = sorted(minutes)
    hour_list = sorted(hours)

    results: list[str] = []
    last_utc = None

    local_start = start_dt + datetime.timedelta(minutes=base_off)
    d = local_start.date() - datetime.timedelta(days=2)
    end_date = local_start.date() + datetime.timedelta(days=40 * 366)

    one_day = datetime.timedelta(days=1)

    while d <= end_date:
        if d.month in months:
            dom_ok = d.day in doms
            dow_ok = ((d.weekday() + 1) % 7) in dows
            hit = (dom_ok or dow_ok) if or_mode else (dom_ok and dow_ok)
            if hit:
                for hh in hour_list:
                    for mm in min_list:
                        local = datetime.datetime(d.year, d.month, d.day, hh, mm, 0)
                        if not has_dst:
                            utc = local - datetime.timedelta(minutes=base_off)
                        else:
                            t_dst = local - datetime.timedelta(minutes=dst_off)
                            t_base = local - datetime.timedelta(minutes=base_off)
                            v_dst = is_dst(t_dst)
                            v_base = not is_dst(t_base)
                            if v_dst:
                                utc = t_dst
                            elif v_base:
                                utc = t_base
                            else:
                                if spring_policy == "shift_forward":
                                    utc = spring_dt
                                else:
                                    continue
                        if last_utc is not None and utc == last_utc:
                            continue
                        last_utc = utc
                        if utc > start_dt:
                            results.append(_fmt(utc))
                            if len(results) >= count:
                                return results
        d += one_day

    return results
