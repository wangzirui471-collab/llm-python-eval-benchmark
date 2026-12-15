import copy


def simulate_gc_cycle(root_ids: set[str], nodes: dict[str, dict]) -> dict:
    data = copy.deepcopy(nodes)
    valid_ids = set(data)
    roots = set(r for r in root_ids if r in valid_ids)
    alive = set(valid_ids)
    freed = []
    rescued = []

    # refs: target -> list of source ids (only from alive sources, valid targets)
    def build_refcount():
        rc = {i: 0 for i in alive}
        for r in roots:
            if r in rc:
                rc[r] += 1
        for src in alive:
            for tgt in data[src]["refs"]:
                if tgt in rc:
                    rc[tgt] += 1
        return rc

    # Phase 1: reference-count cascade. Repeatedly free the lexicographically
    # smallest object with zero refcount. No resurrection here.
    while True:
        rc = build_refcount()
        zero = [i for i in alive if rc.get(i, 0) == 0]
        if not zero:
            break
        victim = min(zero)
        alive.discard(victim)
        freed.append({
            "id": victim,
            "phase": "refcount",
            "finalizer": bool(data[victim].get("finalizer", False)),
        })

    # Phase 2: mark-sweep over survivors.
    def reachable_from(root_set):
        seen = set()
        stack = [r for r in root_set if r in alive]
        while stack:
            cur = stack.pop()
            if cur in seen:
                continue
            seen.add(cur)
            for tgt in data[cur]["refs"]:
                if tgt in alive and tgt not in seen:
                    stack.append(tgt)
        return seen

    reachable = reachable_from(roots)
    garbage = alive - reachable

    # Finalizer resurrection: a garbage object with finalizer+resurrect saves
    # itself and everything reachable from it among the garbage.
    saved = set()
    triggers = set()
    if garbage:
        for gid in garbage:
            spec = data[gid]
            if spec.get("finalizer", False) and spec.get("resurrect", False):
                triggers.add(gid)
                # Collect reachable-from-gid restricted to garbage set.
                stack = [gid]
                local = set()
                while stack:
                    cur = stack.pop()
                    if cur in local or cur not in garbage:
                        continue
                    local.add(cur)
                    for tgt in data[cur]["refs"]:
                        if tgt in garbage and tgt not in local:
                            stack.append(tgt)
                saved |= local
        rescued = sorted(saved)
        # roots_after includes only the objects that TRIGGERED resurrection,
        # not those merely rescued as their reachable dependents.
        roots_after = sorted(roots | triggers)
        to_free = sorted(garbage - saved)
        for gid in to_free:
            freed.append({
                "id": gid,
                "phase": "gc",
                "finalizer": bool(data[gid].get("finalizer", False)),
            })
        alive = reachable | saved
    else:
        roots_after = sorted(roots)

    return {
        "alive": sorted(alive),
        "freed": freed,
        "rescued": rescued,
        "roots_after": roots_after,
    }
