from collections import deque


def max_tree_beacon_value(
    n: int,
    edges: list[tuple[int, int]],
    vals: list[int],
    bonus: int,
) -> int:
    if n == 1:
        return max(0, vals[0])

    adj: list[list[int]] = [[] for _ in range(n)]
    for u, v in edges:
        adj[u].append(v)
        adj[v].append(u)

    deg = [len(adj[u]) for u in range(n)]
    parent = [-1] * n
    order: list[int] = [0]
    dq = deque([0])
    parent[0] = -2
    while dq:
        u = dq.popleft()
        for v in adj[u]:
            if parent[v] == -1:
                parent[v] = u
                order.append(v)
                dq.append(v)

    NEG_INF = -10**30
    dp0 = [0] * n        # dormant, 0 red children
    dp1 = [NEG_INF] * n  # dormant, 1 red child
    dp2 = [0] * n        # red
    dp3 = [0] * n        # blue, needs dormant parent
    dp4 = [NEG_INF] * n  # blue, already has dormant child

    for u in reversed(order):
        s0 = 0
        s1 = NEG_INF
        s2 = vals[u] if (deg[u] & 1) == 0 else -vals[u]
        s3 = 2 * vals[u]
        s4 = NEG_INF

        for v in adj[u]:
            if v == parent[u]:
                continue
            # For u dormant: child can be dormant (dp0/dp1), blue (dp3/dp4), or red (dp2)
            best_non_red = max(dp0[v], dp1[v], dp3[v], dp4[v])
            new_s1 = max(
                s1 + best_non_red if s1 > NEG_INF else NEG_INF,
                s0 + dp2[v] if dp2[v] > NEG_INF else NEG_INF,
            )
            s0 = s0 + best_non_red
            s1 = new_s1

            # For u red: child can be dormant with 0 red children (dp0) or red (dp2 + bonus)
            best_for_red = max(dp0[v], dp2[v] + bonus)
            s2 += best_for_red

            # For u blue: child can be dormant (dp0/dp1 -> supplies u) or blue already supplied (dp4 - bonus)
            best_dormant = max(dp0[v], dp1[v])
            best_blue_child = dp4[v] - bonus if dp4[v] > NEG_INF else NEG_INF
            best_any_blue = max(best_dormant, best_blue_child)
            new_s4 = max(
                s4 + best_any_blue if s4 > NEG_INF else NEG_INF,
                s3 + best_dormant if s3 > NEG_INF else NEG_INF,
            )
            s3 = s3 + best_blue_child if (s3 > NEG_INF and best_blue_child > NEG_INF) else NEG_INF
            s4 = new_s4

        dp0[u] = s0
        dp1[u] = s1
        dp2[u] = s2
        dp3[u] = s3
        dp4[u] = s4

    return max(dp0[0], dp1[0], dp2[0], dp4[0])
