def max_cycle_tax_profit(
    n: int,
    edges: list[tuple[int, int, int]],
    node_bonus: list[int],
    start: int,
) -> int | None:
    if n <= 0:
        return None
    adj = [[] for _ in range(n)]
    for u, v, _t in edges:
        adj[u].append(v)

    # ---------- iterative Tarjan SCC (ids are in reverse topological order) ----------
    UNVISITED = -1
    index = [UNVISITED] * n
    low = [0] * n
    on_stack = bytearray(n)
    comp = [-1] * n
    scc_stack = []
    call_stack = []
    counter = 0
    ncomp = 0
    for root in range(n):
        if index[root] != UNVISITED:
            continue
        index[root] = low[root] = counter
        counter += 1
        scc_stack.append(root)
        on_stack[root] = 1
        call_stack.append((root, iter(adj[root])))
        while call_stack:
            v, it = call_stack[-1]
            advanced = False
            for w in it:
                iw = index[w]
                if iw == UNVISITED:
                    index[w] = low[w] = counter
                    counter += 1
                    scc_stack.append(w)
                    on_stack[w] = 1
                    call_stack.append((w, iter(adj[w])))
                    advanced = True
                    break
                elif on_stack[w]:
                    if iw < low[v]:
                        low[v] = iw
            if advanced:
                continue
            call_stack.pop()
            if call_stack:
                pv = call_stack[-1][0]
                if low[v] < low[pv]:
                    low[pv] = low[v]
            if low[v] == index[v]:
                while True:
                    w = scc_stack.pop()
                    on_stack[w] = 0
                    comp[w] = ncomp
                    if w == v:
                        break
                ncomp += 1

    # ---------- per-SCC statistics ----------
    size = [0] * ncomp
    pos_sum = [0] * ncomp
    forced_neg = [0] * ncomp
    for u in range(n):
        c = comp[u]
        size[c] += 1
        b = node_bonus[u]
        if b > 0:
            pos_sum[c] += b
        elif b < 0 and u % 2 == 0:
            forced_neg[c] += b
    min_in_tax = [None] * ncomp
    for u, v, tax in edges:
        if comp[u] == comp[v]:
            c = comp[u]
            if min_in_tax[c] is None or tax < min_in_tax[c]:
                min_in_tax[c] = tax

    is_cycle = [False] * ncomp
    value = [0] * ncomp
    for c in range(ncomp):
        if size[c] >= 2 or min_in_tax[c] is not None:
            is_cycle[c] = True
            net = pos_sum[c] + forced_neg[c]
            t = min_in_tax[c]
            if t % 2 == 1:
                net -= t * size[c]
            else:
                net += t
            value[c] = net
        else:
            is_cycle[c] = False
    for u in range(n):
        c = comp[u]
        if not is_cycle[c]:
            value[c] = node_bonus[u]

    # ---------- cross-SCC edges with effective tax (keep the cheapest per pair) ----------
    cross: dict[int, int] = {}
    for u, v, tax in edges:
        a = comp[u]
        b = comp[v]
        if a == b:
            continue
        if is_cycle[a] and is_cycle[b]:
            if (u % 2) == (v % 2):
                eff = tax
            else:
                eff = 2 * tax
        elif (u % 2) == (v % 2):
            eff = tax // 2
        else:
            eff = tax
        key = a * ncomp + b
        old = cross.get(key)
        if old is None or eff < old:
            cross[key] = eff
    out = [[] for _ in range(ncomp)]
    for key, eff in cross.items():
        a, b = divmod(key, ncomp)
        out[a].append((b, eff))

    # ---------- longest path on the condensation (process ids high -> low) ----------
    NEG = None
    best = [NEG] * ncomp
    s = comp[start]
    best[s] = value[s]
    for c in range(ncomp - 1, -1, -1):
        cur = best[c]
        if cur is None:
            continue
        for b, eff in out[c]:
            cand = cur - eff + value[b]
            if best[b] is None or cand > best[b]:
                best[b] = cand
    ans = None
    for c in range(ncomp):
        if best[c] is not None and not is_cycle[c]:
            if ans is None or best[c] > ans:
                ans = best[c]
    return ans
