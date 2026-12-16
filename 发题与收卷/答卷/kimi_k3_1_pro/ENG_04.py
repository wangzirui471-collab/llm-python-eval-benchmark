from collections import deque


def simulate_distributed_limiter(policies: dict[str, dict], global_cap: tuple[int, int], requests: list[dict]) -> list[dict]:
    global_window, global_limit = global_cap
    tenant_windows = {}
    tenant_usage = {}
    burst_available = {}
    global_records = deque()
    global_used = 0
    results = []

    def prune(queue, threshold, used):
        while queue and queue[0][0] <= threshold:
            _, cost = queue.popleft()
            used -= cost
        return used

    def release_time(records, used, threshold, window, timestamp):
        if used <= threshold:
            return 0
        remaining = used
        for record_time, cost in records:
            remaining -= cost
            if remaining <= threshold:
                return record_time + window - timestamp
        return None

    for request in requests:
        timestamp = request["ts"]
        tenant = request["tenant"]
        route = request["route"]
        policy = policies.get(tenant, policies.get("default"))
        if policy is None:
            results.append({"allowed": False, "blocked_by": "NO_POLICY", "remaining_tenant": 0, "retry_after_ms": -1})
            continue
        window = policy["window_ms"]
        limit = policy["limit"]
        full_burst = policy["burst"]
        cost = policy.get("cost_map", {}).get(route, 1)
        records = tenant_windows.setdefault(tenant, deque())
        tenant_used = prune(records, timestamp - window, tenant_usage.get(tenant, 0))
        tenant_usage[tenant] = tenant_used
        if tenant not in burst_available or tenant_used == 0:
            burst_available[tenant] = full_burst
        available_burst = burst_available[tenant]
        global_used = prune(global_records, timestamp - global_window, global_used)
        remaining = max(0, limit - tenant_used) + available_burst
        if cost > limit + full_burst or cost > global_limit:
            results.append({"allowed": False, "blocked_by": "EXCEEDS_MAX_COST", "remaining_tenant": remaining, "retry_after_ms": -1})
            continue
        already_over = max(0, tenant_used - limit)
        new_over = max(0, tenant_used + cost - limit)
        delta_burst = new_over - already_over
        tenant_blocked = delta_burst > available_burst
        global_blocked = global_used + cost > global_limit
        if not tenant_blocked and not global_blocked:
            records.append((timestamp, cost))
            global_records.append((timestamp, cost))
            tenant_used += cost
            tenant_usage[tenant] = tenant_used
            global_used += cost
            burst_available[tenant] -= delta_burst
            remaining = max(0, limit - tenant_used) + burst_available[tenant]
            results.append({"allowed": True, "blocked_by": None, "remaining_tenant": remaining, "retry_after_ms": 0})
            continue
        tenant_delay = 0
        global_delay = 0
        if tenant_blocked:
            threshold = limit + available_burst - cost
            gradual = release_time(records, tenant_used, threshold, window, timestamp) if threshold >= 0 else None
            reset = records[-1][0] + window - timestamp if records else 0
            tenant_delay = reset if gradual is None else min(gradual, reset)
        if global_blocked:
            global_delay = release_time(global_records, global_used, global_limit - cost, global_window, timestamp)
            if global_delay is None:
                global_delay = 0
        results.append({
            "allowed": False,
            "blocked_by": "TENANT" if tenant_blocked else "GLOBAL",
            "remaining_tenant": remaining,
            "retry_after_ms": max(tenant_delay, global_delay),
        })
    return results
