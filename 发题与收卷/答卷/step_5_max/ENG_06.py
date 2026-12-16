from collections import OrderedDict, deque
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import ast
import bisect
import csv
import io
import math
import re
import struct
import zlib


def next_cron_occurrences(cron_expr: str, start_utc_iso: str, tz_rule: dict,
                          count: int, spring_policy: str = "skip") -> list[str]:
    if count <= 0:
        return []
    parts = cron_expr.split()
    if len(parts) != 5:
        raise ValueError("cron expression must have five fields")
    minute_text, hour_text, dom_text, month_text, dow_text = parts

    def parse_field(text, minimum, maximum, sunday=False):
        values = set()
        for item in text.split(","):
            step = 1
            if "/" in item:
                item, step_text = item.split("/", 1)
                step = int(step_text)
                if step <= 0:
                    raise ValueError("invalid step")
            if item == "*":
                start, end = minimum, maximum
            elif "-" in item:
                start_text, end_text = item.split("-", 1)
                start, end = int(start_text), int(end_text)
            else:
                start = end = int(item)
            if start < minimum or end > maximum or start > end:
                raise ValueError("field out of range")
            values.update(range(start, end + 1, step))
        if sunday and 7 in values:
            values.remove(7)
            values.add(0)
        return values

    minutes = sorted(parse_field(minute_text, 0, 59))
    hours = sorted(parse_field(hour_text, 0, 23))
    months = parse_field(month_text, 1, 12)
    dom = parse_field(dom_text, 1, 31)
    dow = parse_field(dow_text, 0, 7, sunday=True)
    start = datetime.strptime(start_utc_iso, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    base = int(tz_rule.get("base_offset_min", 0))
    dst = int(tz_rule.get("dst_offset_min", base))
    spring = datetime.strptime(tz_rule["spring_utc"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc) if tz_rule.get("spring_utc") else None
    fall = datetime.strptime(tz_rule["fall_utc"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc) if tz_rule.get("fall_utc") else None
    has_dst = spring is not None and fall is not None and spring < fall and dst != base

    def offset_at(utc_time):
        if has_dst and spring <= utc_time < fall:
            return dst
        return base

    def date_matches(local_date):
        if local_date.month not in months:
            return False
        dom_ok = local_date.day in dom
        dow_ok = ((local_date.weekday() + 1) % 7) in dow
        if dom_text != "*" and dow_text != "*":
            return dom_ok or dow_ok
        return dom_ok and dow_ok

    first_date = (start + timedelta(minutes=min(base, dst))).date() - timedelta(days=1)
    last_date = (start + timedelta(days=366 * 40 + 2)).date()
    triggers = set()
    current_date = first_date
    while current_date <= last_date and len(triggers) < count:
        if date_matches(current_date):
            for hour in hours:
                for minute in minutes:
                    local_naive = datetime(current_date.year, current_date.month, current_date.day,
                                           hour, minute)
                    for offset in {base, dst}:
                        utc_time = (local_naive - timedelta(minutes=offset)).replace(tzinfo=timezone.utc)
                        if utc_time <= start:
                            continue
                        if utc_time + timedelta(minutes=offset_at(utc_time)) != local_naive.replace(tzinfo=timezone.utc):
                            continue
                        if has_dst and offset == base and fall <= utc_time < fall + timedelta(minutes=dst - base):
                            continue  # second fold
                        triggers.add(utc_time)
                    if has_dst and spring_policy == "shift_forward" and spring is not None:
                        missing_start = spring + timedelta(minutes=base)
                        missing_end = spring + timedelta(minutes=dst)
                        local_aware = local_naive.replace(tzinfo=timezone.utc)
                        if missing_start <= local_aware < missing_end and spring > start:
                            triggers.add(spring)
        current_date += timedelta(days=1)
    return [moment.strftime("%Y-%m-%dT%H:%M:%SZ") for moment in sorted(triggers)[:count]]
