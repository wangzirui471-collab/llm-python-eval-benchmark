from datetime import datetime, timedelta


def _parse_utc(text):
    return datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ")


def _parse_cron_field(expression, minimum, maximum):
    values = set()
    for part in expression.split(","):
        if not part:
            raise ValueError("empty cron field component")
        if "/" in part:
            base, step_text = part.split("/", 1)
            step = int(step_text)
            if step <= 0:
                raise ValueError("invalid cron step")
        else:
            base, step = part, 1
        if base == "*":
            start, end = minimum, maximum
        elif "-" in base:
            start_text, end_text = base.split("-", 1)
            start, end = int(start_text), int(end_text)
        else:
            start = end = int(base)
        if start < minimum or end > maximum or start > end:
            raise ValueError("cron field out of range")
        values.update(range(start, end + 1, step))
    return values


def next_cron_occurrences(cron_expr: str, start_utc_iso: str, tz_rule: dict, count: int, spring_policy: str = "skip") -> list[str]:
    if count <= 0:
        return []
    fields = cron_expr.split()
    if len(fields) != 5:
        raise ValueError("cron expression must contain five fields")
    minute_text, hour_text, dom_text, month_text, dow_text = fields
    minutes = sorted(_parse_cron_field(minute_text, 0, 59))
    hours = sorted(_parse_cron_field(hour_text, 0, 23))
    days_of_month = _parse_cron_field(dom_text, 1, 31)
    months = _parse_cron_field(month_text, 1, 12)
    days_of_week = {0 if value == 7 else value for value in _parse_cron_field(dow_text, 0, 7)}
    start_utc = _parse_utc(start_utc_iso)
    base_offset = int(tz_rule["base_offset_min"])
    dst_offset = int(tz_rule["dst_offset_min"])
    spring_text = tz_rule.get("spring_utc")
    fall_text = tz_rule.get("fall_utc")
    spring = _parse_utc(spring_text) if spring_text else None
    fall = _parse_utc(fall_text) if fall_text else None
    dst_enabled = spring is not None and fall is not None and spring < fall and dst_offset > base_offset

    def offset_at(utc_time):
        if dst_enabled and spring <= utc_time < fall:
            return dst_offset
        return base_offset

    local_start = start_utc + timedelta(minutes=offset_at(start_utc))
    current_date = local_start.date()
    try:
        end_date = current_date.replace(year=current_date.year + 40)
    except ValueError:
        end_date = current_date.replace(year=current_date.year + 40, day=28)
    gap_start = spring + timedelta(minutes=base_offset) if dst_enabled else None
    gap_end = spring + timedelta(minutes=dst_offset) if dst_enabled else None
    output = []
    emitted = set()
    one_day = timedelta(days=1)
    while current_date <= end_date and len(output) < count:
        dom_match = current_date.day in days_of_month
        dow = (current_date.weekday() + 1) % 7
        dow_match = dow in days_of_week
        if dom_text != "*" and dow_text != "*":
            day_match = dom_match or dow_match
        else:
            day_match = dom_match and dow_match
        if current_date.month in months and day_match:
            candidates = set()
            for hour in hours:
                for minute in minutes:
                    local_time = datetime(current_date.year, current_date.month, current_date.day, hour, minute)
                    occurrences = []
                    for offset in {base_offset, dst_offset}:
                        utc_time = local_time - timedelta(minutes=offset)
                        if offset_at(utc_time) == offset:
                            occurrences.append(utc_time)
                    if occurrences:
                        candidates.add(min(occurrences))
                    elif (spring_policy == "shift_forward" and dst_enabled
                          and gap_start <= local_time < gap_end):
                        candidates.add(spring)
            for utc_time in sorted(candidates):
                if utc_time <= start_utc or utc_time in emitted:
                    continue
                emitted.add(utc_time)
                output.append(utc_time.strftime("%Y-%m-%dT%H:%M:%SZ"))
                if len(output) >= count:
                    break
        current_date += one_day
    return output
