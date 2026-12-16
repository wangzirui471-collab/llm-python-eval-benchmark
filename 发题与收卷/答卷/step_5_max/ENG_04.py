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


def simulate_distributed_limiter(policies: dict[str, dict], global_cap: tuple[int, int],
                                 requests: list[dict]) -> list[dict]:
    global_window, global_limit = global_cap
    global_queue = deque()
    global_used = 0
    tenant_queues = {}
    tenant_used = {}
    burst_available = {}
    output = []

    def expire(queue, used, window, timestamp):
        while queue and queue[0][0] <= timestamp - window:
            _, cost = queue.popleft()
            used -= cost
        return used

    for request in requests:
        timestamp = int(request["ts"])
        tenant = request["tenant"]
        route = request["route"]
        policy = policies.get(tenant, policies.get("default"))
        if policy is None:
            output.append({"allowed": False, "blocked_by": "NO_POLICY",
                           "remaining_tenant": 0, "retry_after_ms": -1})
            continue
        window = int(policy["window_ms"])
        limit = int(policy["limit"])
        burst = int(policy["burst"])
        cost = int(policy.get("cost_map", {}).get(route, 1))
        queue = tenant_queues.setdefault(tenant, deque())
        used = tenant_used.get(tenant, 0)
        used = expire(queue, used, window, timestamp)
        tenant_used[tenant] = used
        if used == 0:
            burst_available[tenant] = burst
        burst_avail = burst_available.get(tenant, burst)
        global_used = expire(global_queue, global_used, global_window, timestamp)
        remaining = max(0, limit - used) + burst_avail
        if cost > limit + burst or cost > global_limit:
            output.append({"allowed": False, "blocked_by": "EXCEEDS_MAX_COST",
                           "remaining_tenant": remaining, "retry_after_ms": -1})
            continue
        already_over = max(0, used - limit)
        new_over = max(0, used + cost - limit)
        delta_burst = new_over - already_over
        tenant_ok = delta_burst <= burst_avail
        global_ok = global_used + cost <= global_limit
        if tenant_ok and global_ok:
            queue.append((timestamp, cost))
            tenant_used[tenant] = used + cost
            burst_available[tenant] = burst_avail - delta_burst
            global_queue.append((timestamp, cost))
            global_used += cost
            output.append({"allowed": True, "blocked_by": None,
                           "remaining_tenant": remaining, "retry_after_ms": 0})
            continue
        dt_tenant = None
        if not tenant_ok:
            reduced = used
            for old_time, old_cost in queue:
                reduced -= old_cost
                if reduced + cost <= limit + burst_avail - cost:
                    dt_tenant = old_time + window - timestamp
                    break
            full_expiry = queue[-1][0] + window - timestamp if queue else 0
            dt_tenant = full_expiry if dt_tenant is None else min(dt_tenant, full_expiry)
        dt_global = 0
        if not global_ok:
            reduced = global_used
            for old_time, old_cost in global_queue:
                reduced -= old_cost
                if reduced + cost <= global_limit:
                    dt_global = old_time + global_window - timestamp
                    break
        retry = max(dt_tenant or 0, dt_global)
        output.append({"allowed": False, "blocked_by": "TENANT" if not tenant_ok else "GLOBAL",
                       "remaining_tenant": remaining, "retry_after_ms": retry})
    return output
