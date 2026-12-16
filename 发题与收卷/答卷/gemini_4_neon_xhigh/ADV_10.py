import heapq
from collections import deque


def simulate_gc_cycle(root_ids: set[str], nodes: dict[str, dict]) -> dict:
    valid_nodes = set(nodes.keys())
    roots = {r for r in root_ids if r in valid_nodes}

    refs: dict[str, list[str]] = {}
    finalizer: dict[str, bool] = {}
    resurrect: dict[str, bool] = {}
    refcount: dict[str, int] = {nid: (1 if nid in roots else 0) for nid in valid_nodes}

    for nid, spec in nodes.items():
        out_refs = [t for t in spec.get("refs", []) if t in valid_nodes]
        refs[nid] = out_refs
        finalizer[nid] = bool(spec.get("finalizer", False))
        resurrect[nid] = bool(spec.get("resurrect", False))
        for t in out_refs:
            refcount[t] += 1

    # Phase 1: Reference counting cascade
    alive = set(valid_nodes)
    freed: list[dict] = []
    heap = [nid for nid in alive if refcount[nid] == 0]
    heapq.heapify(heap)

    while heap:
        u = heapq.heappop(heap)
        if u not in alive:
            continue
        alive.remove(u)
        freed.append({"id": u, "phase": "refcount", "finalizer": finalizer[u]})
        for v in refs[u]:
            if v in alive:
                refcount[v] -= 1
                if refcount[v] == 0:
                    heapq.heappush(heap, v)

    # Phase 2: Cycle GC + resurrection
    reachable: set[str] = set()
    dq = deque(r for r in roots if r in alive)
    for r in dq:
        reachable.add(r)
    while dq:
        u = dq.popleft()
        for v in refs[u]:
            if v in alive and v not in reachable:
                reachable.add(v)
                dq.append(v)

    unreachable = alive - reachable
    resurrectors = {u for u in unreachable if finalizer[u] and resurrect[u]}
    rescued: set[str] = set()
    dq = deque(resurrectors)
    for u in dq:
        rescued.add(u)
    while dq:
        u = dq.popleft()
        for v in refs[u]:
            if v in unreachable and v not in rescued:
                rescued.add(v)
                dq.append(v)

    gc_freed = sorted(unreachable - rescued)
    for u in gc_freed:
        alive.remove(u)
        freed.append({"id": u, "phase": "gc", "finalizer": finalizer[u]})

    roots_after = sorted(roots | resurrectors)
    return {
        "alive": sorted(alive),
        "freed": freed,
        "rescued": sorted(rescued),
        "roots_after": roots_after,
    }
