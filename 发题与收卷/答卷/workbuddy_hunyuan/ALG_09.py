from collections import deque


def solve_switch_network(
    n: int,
    costs: list[tuple[int, int]],
    constraints: list[tuple],
    comp_penalty: int,
    require_odd_total: bool,
) -> tuple[int, list[int]] | None:
    if n == 0:
        return (0, []) if not require_odd_total else None

    adj: list[list[tuple[int, int]]] = [[] for _ in range(n)]
    fixes: dict[int, int] = {}
    for c in constraints:
        kind = c[0]
        if kind == "FIX":
            u, val = c[1], c[2]
            old = fixes.get(u)
            if old is not None and old != val:
                return None
            fixes[u] = val
        else:
            u, v = c[1], c[2]
            if kind == "EQ":
                p = 0
            elif kind == "NEQ":
                p = 1
            elif kind == "PARITY_LOCK":
                p = (u ^ v) & 1
            else:
                return None
            adj[u].append((v, p))
            adj[v].append((u, p))

    color = [-1] * n
    cid = [-1] * n
    comps: list[list[int]] = []
    for s in range(n):
        if color[s] != -1:
            continue
        idx = len(comps)
        nodes = []
        color[s] = 0
        q = deque([s])
        while q:
            u = q.popleft()
            cid[u] = idx
            nodes.append(u)
            for v, p in adj[u]:
                want = color[u] ^ p
                if color[v] == -1:
                    color[v] = want
                    q.append(v)
                elif color[v] != want:
                    return None
        comps.append(nodes)

    K = len(comps)
    allowed = [[True, True] for _ in range(K)]
    for u, val in fixes.items():
        c = cid[u]
        t = val ^ color[u]
        other = 1 - t
        allowed[c][other] = False

    comp_cost = [[0, 0] for _ in range(K)]
    comp_par = [[0, 0] for _ in range(K)]
    comp_min_node: list[int] = []
    for c, nodes in enumerate(comps):
        comp_min_node.append(min(nodes))
        size = len(nodes)
        for t in (0, 1):
            total = 0
            ones = 0
            for u in nodes:
                x = color[u] ^ t
                total += costs[u][x]
                ones += x
            if size >= 2 and (ones & 1):
                total += comp_penalty
            comp_cost[c][t] = total
            comp_par[c][t] = ones & 1

    sorted_comps = sorted(range(K), key=lambda c: comp_min_node[c])
    rank = [0] * K
    for i, c in enumerate(sorted_comps):
        rank[c] = i
    sc = [comp_cost[c] for c in sorted_comps]
    sp = [comp_par[c] for c in sorted_comps]
    sa = [allowed[c] for c in sorted_comps]

    INF = 10 ** 60
    suffix = [[INF, INF] for _ in range(K + 1)]
    suffix[K][0] = 0
    for i in range(K - 1, -1, -1):
        for need in (0, 1):
            best = INF
            for t in (0, 1):
                if not sa[i][t]:
                    continue
                nxt = suffix[i + 1][need ^ sp[i][t]]
                if nxt >= INF:
                    continue
                val = sc[i][t] + nxt
                if val < best:
                    best = val
            suffix[i][need] = best

    target = 1 if require_odd_total else 0
    if suffix[0][target] >= INF:
        return None

    chosen = [0] * K
    need = target
    total_cost = 0
    for i in range(K):
        c = sorted_comps[i]
        pref_t = color[comp_min_node[c]]
        chosen_t = pref_t
        for t in (pref_t, 1 - pref_t):
            if not sa[i][t]:
                continue
            nxt = suffix[i + 1][need ^ sp[i][t]]
            if nxt >= INF:
                continue
            if sc[i][t] + nxt == suffix[i][need]:
                chosen_t = t
                break
        chosen[c] = chosen_t
        total_cost += sc[i][chosen_t]
        need ^= sp[i][chosen_t]

    assignment = [color[u] ^ chosen[cid[u]] for u in range(n)]
    return total_cost, assignment
