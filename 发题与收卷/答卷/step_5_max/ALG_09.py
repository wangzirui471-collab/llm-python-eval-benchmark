from collections import deque
from heapq import heappop, heappush


def solve_switch_network(
    n: int,
    costs: list[tuple[int, int]],
    constraints: list[tuple],
    comp_penalty: int,
    require_odd_total: bool,
) -> tuple[int, list[int]] | None:
    if n == 0:
        return None if require_odd_total else (0, [])
    parent = list(range(n))
    rank = [0] * n
    parity = [0] * n  # x[u] xor x[parent[u]]

    def find(u):
        if parent[u] != u:
            root, rel = find(parent[u])
            parity[u] ^= rel
            parent[u] = root
        return parent[u], parity[u]

    def unite_relation(u, v, relation):
        ru, pu = find(u)
        rv, pv = find(v)
        if ru == rv:
            return (pu ^ pv) == relation
        if rank[ru] < rank[rv]:
            ru, rv = rv, ru
        parent[rv] = ru
        parity[rv] = pu ^ pv ^ relation
        if rank[ru] == rank[rv]:
            rank[ru] += 1
        return True

    fixed = {}
    fix_requests = []
    for constraint in constraints:
        kind = constraint[0]
        if kind in ("EQ", "NEQ", "PARITY_LOCK"):
            u, v = int(constraint[1]), int(constraint[2])
            relation = 0 if kind == "EQ" else (1 if kind == "NEQ" else ((u ^ v) & 1))
            if not unite_relation(u, v, relation):
                return None
        elif kind == "FIX":
            u, value = int(constraint[1]), int(constraint[2])
            fix_requests.append((u, value))
    for u, value in fix_requests:
        root, rel = find(u)
        required = value ^ rel
        if root in fixed and fixed[root] != required:
            return None
        fixed[root] = required
    components = {}
    for u in range(n):
        root, rel = find(u)
        components.setdefault(root, []).append((u, rel))
    # Each component has two orientations.  Store cost, ones parity, ones count.
    options = []
    for root, nodes in components.items():
        opts = []
        for orientation in (0, 1):
            if root in fixed and fixed[root] != orientation:
                continue
            total = 0
            ones = 0
            assignment = {}
            for u, rel in nodes:
                value = orientation ^ rel
                assignment[u] = value
                total += costs[u][value]
                ones += value
            if len(nodes) >= 2 and ones % 2:
                total += comp_penalty
            opts.append((total, ones % 2, ones, assignment))
        if not opts:
            return None
        options.append((min(u for u, _ in nodes), opts))
    options.sort(key=lambda item: item[0])
    # Suffix DP over global parity.  Also reconstruct lexicographically by
    # trying orientation 0 first at each component in minimum-node order.
    m = len(options)
    suffix = [[10**100, 10**100] for _ in range(m + 1)]
    suffix[m][0] = 0
    for i in range(m - 1, -1, -1):
        for p in (0, 1):
            suffix[i][p] = min(cost + suffix[i + 1][p ^ ones_parity]
                               for cost, ones_parity, _, _ in options[i][1])
    target = 1 if require_odd_total else 0
    if suffix[0][target] >= 10**100 // 2:
        return None
    assignment = [0] * n
    current_parity = target
    for i, (_, opts) in enumerate(options):
        feasible = []
        for cost, ones_parity, _, values in opts:
            rest = suffix[i + 1][current_parity ^ ones_parity]
            if rest < 10**100 // 2:
                feasible.append((cost + rest, values))
        if not feasible:
            return None
        best_cost = min(value[0] for value in feasible)
        # Orientation 0 is lexicographically smaller because the component's
        # minimum node is the first position where its two choices differ.
        chosen = None
        for candidate_cost, values in feasible:
            if candidate_cost == best_cost:
                orientation = values[min(values)]
                if chosen is None or orientation < chosen[0]:
                    chosen = (orientation, values)
        values = chosen[1]
        for u, value in values.items():
            assignment[u] = value
        current_parity ^= sum(values.values()) % 2
    return suffix[0][target], assignment
