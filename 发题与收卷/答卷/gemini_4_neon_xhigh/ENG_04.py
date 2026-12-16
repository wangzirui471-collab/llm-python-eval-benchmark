from collections import deque


def simulate_distributed_limiter(
    policies: dict[str, dict],
    global_cap: tuple[int, int],
    requests: list[dict],
) -> list[dict]:
    g_win, g_lim = global_cap
    g_dq: deque[tuple[int, int]] = deque()
    g_used = 0

    t_dqs: dict[str, deque[tuple[int, int]]] = {}
    t_used: dict[str, int] = {}
    t_burst: dict[str, int] = {}

    results: list[dict] = []

    for req in requests:
        ts = req["ts"]
        tenant = req["tenant"]
        route = req["route"]

        while g_dq and g_dq[0][0] <= ts - g_win:
            _, c = g_dq.popleft()
            g_used -= c

        policy = policies.get(tenant) or policies.get("default")
        if policy is None:
            results.append({
                "allowed": False,
                "blocked_by": "NO_POLICY",
                "remaining_tenant": 0,
                "retry_after_ms": -1,
            })
            continue

        win = policy["window_ms"]
        lim = policy["limit"]
        burst_max = policy["burst"]
        cost = policy.get("cost_map", {}).get(route, 1)

        if tenant not in t_dqs:
            t_dqs[tenant] = deque()
            t_used[tenant] = 0
            t_burst[tenant] = burst_max

        dq = t_dqs[tenant]
        used = t_used[tenant]
        while dq and dq[0][0] <= ts - win:
            _, c = dq.popleft()
            used -= c
        t_used[tenant] = used
        if used == 0:
            t_burst[tenant] = burst_max
        b_avail = t_burst[tenant]

        if cost > lim + burst_max or cost > g_lim:
            results.append({
                "allowed": False,
                "blocked_by": "EXCEEDS_MAX_COST",
                "remaining_tenant": max(0, lim - used) + b_avail,
                "retry_after_ms": -1,
            })
            continue

        already_over = max(0, used - lim)
        new_over = max(0, used + cost - lim)
        delta_burst = new_over - already_over

        tenant_ok = delta_burst <= b_avail
        global_ok = g_used + cost <= g_lim

        if tenant_ok and global_ok:
            dq.append((ts, cost))
            t_used[tenant] = used + cost
            t_burst[tenant] = b_avail - delta_burst
            g_dq.append((ts, cost))
            g_used += cost
            rem = max(0, lim - t_used[tenant]) + t_burst[tenant]
            results.append({
                "allowed": True,
                "blocked_by": None,
                "remaining_tenant": rem,
                "retry_after_ms": 0,
            })
        else:
            blocked_by = "TENANT" if not tenant_ok else "GLOBAL"
            dt_tenant = 0
            if not tenant_ok:
                cands = []
                # Option 1: evict early items until new_used <= lim + b_avail - cost
                target = lim + b_avail - cost
                if target >= 0:
                    sim_used = used
                    for t_i, c_i in dq:
                        sim_used -= c_i
                        if sim_used <= target:
                            cands.append((t_i + win) - ts)
                            break
                # Option 2: wait until entire window clears and burst refills
                if dq:
                    cands.append((dq[-1][0] + win) - ts)
                dt_tenant = min(cands) if cands else 0

            dt_global = 0
            if not global_ok:
                sim_g = g_used
                for t_i, c_i in g_dq:
                    sim_g -= c_i
                    if sim_g + cost <= g_lim:
                        dt_global = (t_i + g_win) - ts
                        break

            results.append({
                "allowed": False,
                "blocked_by": blocked_by,
                "remaining_tenant": max(0, lim - used) + b_avail,
                "retry_after_ms": max(dt_tenant, dt_global),
            })

    return results
