from collections import deque


def simulate_distributed_limiter(
    policies: dict[str, dict],
    global_cap: tuple[int, int],
    requests: list[dict],
) -> list[dict]:
    g_window, g_limit = global_cap
    tenant_logs: dict[str, deque] = {}
    tenant_used: dict[str, int] = {}
    burst_avail: dict[str, int] = {}
    g_log: deque = deque()
    g_used = 0
    out = []

    for req in requests:
        ts = req["ts"]
        tenant = req["tenant"]
        route = req["route"]
        pol = policies.get(tenant)
        if pol is None:
            pol = policies.get("default")
        if pol is None:
            out.append({
                "ts": ts, "tenant": tenant, "route": route,
                "allowed": False, "blocked_by": "NO_POLICY",
                "remaining_tenant": 0, "retry_after_ms": -1,
            })
            continue
        w = pol["window_ms"]
        limit = pol["limit"]
        burst = pol["burst"]
        cost = pol.get("cost_map", {}).get(route, 1)

        dq = tenant_logs.setdefault(tenant, deque())
        used = tenant_used.get(tenant, 0)
        while dq and dq[0][0] <= ts - w:
            used -= dq.popleft()[1]
        if used == 0:
            burst_avail[tenant] = burst
        ba = burst_avail.get(tenant, burst)
        while g_log and g_log[0][0] <= ts - g_window:
            g_used -= g_log.popleft()[1]

        remaining = max(0, limit - used) + ba
        if cost > limit + burst or cost > g_limit:
            out.append({
                "ts": ts, "tenant": tenant, "route": route,
                "allowed": False, "blocked_by": "EXCEEDS_MAX_COST",
                "remaining_tenant": remaining, "retry_after_ms": -1,
            })
            tenant_used[tenant] = used
            continue

        already_over = max(0, used - limit)
        new_over = max(0, used + cost - limit)
        delta = new_over - already_over
        tenant_ok = delta <= ba
        global_ok = g_used + cost <= g_limit
        if tenant_ok and global_ok:
            dq.append((ts, cost))
            used += cost
            g_log.append((ts, cost))
            g_used += cost
            ba -= delta
            burst_avail[tenant] = ba
            tenant_used[tenant] = used
            out.append({
                "ts": ts, "tenant": tenant, "route": route,
                "allowed": True, "blocked_by": None,
                "remaining_tenant": max(0, limit - used) + ba,
                "retry_after_ms": 0,
            })
            continue

        # retry_after computation
        dt_tenant = None
        acc = used
        for t_i, c_i in dq:
            acc -= c_i
            if acc + cost <= limit + ba:
                dt_tenant = (t_i + w) - ts
                break
        full = (dq[-1][0] + w) - ts if dq else 0
        if dt_tenant is None:
            dt_tenant = full
        else:
            dt_tenant = min(dt_tenant, full)
        dt_global = 0
        g_acc = g_used
        for t_i, c_i in g_log:
            g_acc -= c_i
            if g_acc + cost <= g_limit:
                dt_global = (t_i + g_window) - ts
                break
        retry = max(dt_tenant, dt_global)
        tenant_used[tenant] = used
        burst_avail[tenant] = ba
        out.append({
            "ts": ts, "tenant": tenant, "route": route,
            "allowed": False,
            "blocked_by": "TENANT" if not tenant_ok else "GLOBAL",
            "remaining_tenant": remaining,
            "retry_after_ms": retry,
        })
    return out
