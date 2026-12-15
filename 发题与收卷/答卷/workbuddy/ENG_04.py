def _prune(dq, ts, window_ms):
    """Drop entries with t <= ts - window_ms. Returns list of (t, cost)."""
    cutoff = ts - window_ms
    while dq and dq[0][0] <= cutoff:
        dq.pop(0)
    return dq


def _used(dq):
    return sum(c for _, c in dq)


def simulate_distributed_limiter(
    policies: dict[str, dict],
    global_cap: tuple[int, int],
    requests: list[dict],
) -> list[dict]:
    gw_ms, g_limit = global_cap
    default_policy = policies.get("default")
    g_dq = []  # global sliding window list of (ts, cost), time non-decreasing
    t_dqs = {}       # tenant -> deque of (ts, cost)
    burst_avail = {}  # tenant -> current burst allowance
    out = []

    for req in requests:
        ts = req["ts"]
        tenant = req["tenant"]
        route = req.get("route", "")
        _prune(g_dq, ts, gw_ms)
        g_used = _used(g_dq)

        policy = policies.get(tenant, default_policy)
        if policy is None:
            out.append({
                "tenant": tenant, "ts": ts, "cost": 0,
                "allowed": False, "blocked_by": "NO_POLICY",
                "retry_after_ms": -1, "remaining_tenant": 0,
            })
            continue

        window_ms = policy["window_ms"]
        limit = policy["limit"]
        burst = policy["burst"]
        cost = policy.get("cost_map", {}).get(route, 1)

        dq = t_dqs.setdefault(tenant, [])
        _prune(dq, ts, window_ms)
        tenant_used = _used(dq)

        # Burst refill: if this tenant's active window cost naturally dropped
        # to zero, its burst allowance is restored to full.
        if tenant_used == 0:
            burst_avail[tenant] = burst
        if tenant not in burst_avail:
            burst_avail[tenant] = burst
        b_avail = burst_avail[tenant]

        rem_tenant = max(0, limit - tenant_used) + b_avail

        if cost > limit + burst or cost > g_limit:
            out.append({
                "tenant": tenant, "ts": ts, "cost": cost,
                "allowed": False, "blocked_by": "EXCEEDS_MAX_COST",
                "retry_after_ms": -1, "remaining_tenant": rem_tenant,
            })
            continue

        already_over = max(0, tenant_used - limit)
        new_over = max(0, tenant_used + cost - limit)
        delta_burst = new_over - already_over
        tenant_ok = delta_burst <= b_avail
        global_ok = g_used + cost <= g_limit

        if tenant_ok and global_ok:
            dq.append((ts, cost))
            g_dq.append((ts, cost))
            burst_avail[tenant] = b_avail - delta_burst
            out.append({
                "tenant": tenant, "ts": ts, "cost": cost,
                "allowed": True, "blocked_by": None,
                "retry_after_ms": 0, "remaining_tenant": 0,
            })
            continue

        # Blocked: do NOT record this request in any window.
        if not tenant_ok:
            blocked = "TENANT"
        else:
            blocked = "GLOBAL"

        # ---- tenant-side retry delay ----
        dt_tenant = None
        # (1) earliest time when enough early entries expire so that
        #     new_used <= limit + b_avail - cost. Only when base is feasible.
        target = limit + b_avail - cost
        if target <= tenant_used:
            # Need to shed tenant_used - target cost from the front.
            need = tenant_used - target
            shed = 0
            candidate = None
            for i, (t, c) in enumerate(dq):
                shed += c
                if shed >= need:
                    # entry i expires at ts = t + window_ms (prune removes t <= ts-window_ms)
                    candidate = (t + window_ms) - ts
                    break
            if candidate is not None:
                dt_tenant = max(0, candidate)
        # (2) full reset when all current entries expire -> burst restored.
        if dq:
            full_reset = (dq[-1][0] + window_ms) - ts
            dt_tenant = full_reset if dt_tenant is None else min(dt_tenant, max(0, full_reset))
        if dt_tenant is None:
            dt_tenant = 0

        # ---- global-side retry delay ----
        dt_global = 0
        g_need_cost = g_used + cost - g_limit  # amount of global cost to shed
        if g_need_cost > 0:
            shed = 0
            for i, (t, c) in enumerate(g_dq):
                shed += c
                if shed >= g_need_cost:
                    dt_global = max(0, (t + gw_ms) - ts)
                    break

        retry = max(dt_tenant, dt_global)
        out.append({
            "tenant": tenant, "ts": ts, "cost": cost,
            "allowed": False, "blocked_by": blocked,
            "retry_after_ms": retry, "remaining_tenant": rem_tenant,
        })

    return out
