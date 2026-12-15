from collections import deque


def simulate_distributed_limiter(policies: dict[str, dict], global_cap: tuple[int, int], requests: list[dict]) -> list[dict]:
    g_window, g_limit = global_cap

    tenant_dq: dict[str, deque] = {}
    tenant_used: dict[str, int] = {}
    burst_avail: dict[str, int] = {}
    g_dq: deque = deque()
    g_used = 0

    out = []

    for req in requests:
        ts = req["ts"]
        tenant = req["tenant"]
        route = req["route"]

        policy = policies.get(tenant)
        if policy is None:
            policy = policies.get("default")
        if policy is None:
            out.append({"ts": ts, "tenant": tenant, "route": route, "allowed": False,
                        "blocked_by": "NO_POLICY", "remaining_tenant": 0, "retry_after_ms": -1})
            continue

        w = policy["window_ms"]
        limit = policy["limit"]
        burst = policy["burst"]

        dq = tenant_dq.get(tenant)
        if dq is None:
            dq = deque()
            tenant_dq[tenant] = dq
        used = tenant_used.get(tenant, 0)

        cutoff = ts - w
        while dq and dq[0][0] <= cutoff:
            used -= dq.popleft()[1]
        tenant_used[tenant] = used

        gcut = ts - g_window
        while g_dq and g_dq[0][0] <= gcut:
            g_used -= g_dq.popleft()[1]

        ba = burst_avail.get(tenant, burst)
        if used == 0:
            ba = burst
        burst_avail[tenant] = ba

        cost = policy.get("cost_map", {}).get(route, 1)

        if cost > limit + burst or cost > g_limit:
            out.append({"ts": ts, "tenant": tenant, "route": route, "allowed": False,
                        "blocked_by": "EXCEEDS_MAX_COST",
                        "remaining_tenant": max(0, limit - used) + ba,
                        "retry_after_ms": -1})
            continue

        already_over = max(0, used - limit)
        new_over = max(0, used + cost - limit)
        delta = new_over - already_over

        tenant_ok = delta <= ba
        global_ok = g_used + cost <= g_limit

        if tenant_ok and global_ok:
            dq.append((ts, cost))
            tenant_used[tenant] = used + cost
            g_dq.append((ts, cost))
            g_used += cost
            burst_avail[tenant] = ba - delta
            out.append({"ts": ts, "tenant": tenant, "route": route, "allowed": True,
                        "blocked_by": None, "retry_after_ms": 0,
                        "remaining_tenant": max(0, limit - (used + cost)) + (ba - delta)})
            continue

        blocked_by = "TENANT" if not tenant_ok else "GLOBAL"

        # ---- 租户侧重试时间 ----
        dt1 = None
        if used + cost <= limit + ba:
            dt1 = 0
        else:
            removed = 0
            for (t, c) in dq:
                removed += c
                if used - removed + cost <= limit + ba:
                    dt1 = t + w - ts
                    break

        dt2 = (dq[-1][0] + w - ts) if dq else 0

        if dt1 is None:
            dt_tenant = dt2
        else:
            dt_tenant = dt1 if dt1 < dt2 else dt2

        # ---- 全局侧重试时间 ----
        if g_used + cost <= g_limit:
            dt_global = 0
        else:
            dt_global = None
            removed = 0
            for (t, c) in g_dq:
                removed += c
                if g_used - removed + cost <= g_limit:
                    dt_global = t + g_window - ts
                    break
            if dt_global is None:
                dt_global = 0

        retry = dt_tenant if dt_tenant > dt_global else dt_global

        out.append({"ts": ts, "tenant": tenant, "route": route, "allowed": False,
                    "blocked_by": blocked_by,
                    "remaining_tenant": max(0, limit - used) + ba,
                    "retry_after_ms": retry})

    return out
