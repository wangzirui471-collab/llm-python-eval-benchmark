import heapq
from collections import deque


def simulate_gc_cycle(root_ids: set[str], nodes: dict[str, dict]) -> dict:
    alive = set(nodes)
    edges = {}
    for oid, spec in nodes.items():
        edges[oid] = [t for t in spec.get("refs", []) or [] if t in nodes]
    roots = {r for r in (root_ids or set()) if r in nodes}
    refcount = {oid: (1 if oid in roots else 0) for oid in alive}
    for oid, outs in edges.items():
        for t in outs:
            refcount[t] += 1

    freed = []
    zero = [oid for oid in alive if refcount[oid] == 0]
    heapq.heapify(zero)
    while zero:
        oid = heapq.heappop(zero)
        if oid not in alive or refcount[oid] != 0:
            continue
        alive.remove(oid)
        freed.append({"id": oid, "phase": "refcount", "finalizer": bool(nodes[oid].get("finalizer", False))})
        for t in edges[oid]:
            if t in alive:
                refcount[t] -= 1
                if refcount[t] == 0:
                    heapq.heappush(zero, t)

    reachable = set()
    q = deque(r for r in roots if r in alive)
    reachable.update(q)
    while q:
        u = q.popleft()
        for t in edges[u]:
            if t in alive and t not in reachable:
                reachable.add(t)
                q.append(t)
    garbage = alive - reachable

    trigger = {g for g in garbage
               if nodes[g].get("finalizer", False) and nodes[g].get("resurrect", False)}
    rescued = set()
    for start in trigger:
        stack = [start]
        seen = set()
        while stack:
            u = stack.pop()
            if u in seen:
                continue
            seen.add(u)
            if u in garbage:
                rescued.add(u)
            for t in edges[u]:
                if t in alive and t not in seen:
                    stack.append(t)
    to_free = garbage - rescued
    for oid in sorted(to_free):
        freed.append({"id": oid, "phase": "gc", "finalizer": bool(nodes[oid].get("finalizer", False))})
    alive -= to_free
    return {
        "alive": sorted(alive),
        "freed": freed,
        "rescued": sorted(rescued),
        "roots_after": sorted(roots | trigger),
    }
