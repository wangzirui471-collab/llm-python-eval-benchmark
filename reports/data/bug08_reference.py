import heapq

def schedule_cron_jobs_legacy(jobs: list[dict], attempts_outcomes: dict[str, list[bool]], max_global_ticks: int) -> dict:
    specs: dict[str, dict] = {}
    deps_of: dict[str, list[tuple[str, str]]] = {}
    rev_deps: dict[str, list[tuple[str, str]]] = {}
    state: dict[str, str] = {}
    attempts_used: dict[str, int] = {}
    pending_deps: dict[str, int] = {}
    for raw in jobs or []:
        if not isinstance(raw, dict):
            continue
        jid = str(raw.get("id", "")).strip()
        if not jid:
            continue
        try:
            mr = max(0, int(raw.get("max_retries", 0)))
        except (TypeError, ValueError):
            mr = 0
        try:
            prio = int(raw.get("priority", 0))
        except (TypeError, ValueError):
            prio = 0
        parsed = []
        for d in raw.get("deps", []) or []:
            if isinstance(d, str):
                did, mode = d.strip(), "HARD"
            elif isinstance(d, dict):
                did = str(d.get("id", "")).strip()
                mode = str(d.get("mode", "HARD")).strip().upper()
                if mode not in ("HARD", "SOFT"):
                    mode = "HARD"
            else:
                continue
            if did:
                parsed.append((did, mode))
                rev_deps.setdefault(did, []).append((jid, mode))
        specs[jid] = {"max_retries": mr, "priority": prio}
        deps_of[jid] = parsed
        state[jid] = "PENDING"
        attempts_used[jid] = 0
        pending_deps[jid] = len(parsed)

    ready_heap: list[tuple[int, str]] = []
    for jid in specs:
        if pending_deps[jid] == 0:
            heapq.heappush(ready_heap, (-specs[jid]["priority"], jid))

    def on_terminal(term_id: str, term_state: str) -> None:
        queue = [(term_id, term_state)]
        while queue:
            cur_id, cur_st = queue.pop(0)
            for child_id, mode in rev_deps.get(cur_id, []):
                cst = state.get(child_id)
                if cst not in ("PENDING", "RETRYING"):
                    continue
                if mode == "HARD" and cur_st in ("FAILED", "SKIPPED"):
                    state[child_id] = "SKIPPED"
                    queue.append((child_id, "SKIPPED"))
                else:
                    pending_deps[child_id] -= 1
                    if pending_deps[child_id] == 0:
                        heapq.heappush(ready_heap, (-specs[child_id]["priority"], child_id))

    history: list[tuple[int, str, str]] = []
    tick = 0
    limit = max(0, int(max_global_ticks))
    outcomes = attempts_outcomes or {}
    while tick < limit and ready_heap:
        neg_prio, jid = heapq.heappop(ready_heap)
        if state[jid] not in ("PENDING", "RETRYING"):
            continue
        idx = attempts_used[jid]
        attempts_used[jid] = idx + 1
        tick += 1
        olist = outcomes.get(jid, [])
        ok = bool(olist[idx]) if idx < len(olist) else False
        if ok:
            state[jid] = "COMPLETED"
            history.append((tick, jid, "OK"))
            on_terminal(jid, "COMPLETED")
        else:
            history.append((tick, jid, "FAIL"))
            if attempts_used[jid] <= specs[jid]["max_retries"]:
                state[jid] = "RETRYING"
                heapq.heappush(ready_heap, (neg_prio, jid))
            else:
                state[jid] = "FAILED"
                on_terminal(jid, "FAILED")

    return {
        "completed": sorted(j for j, s in state.items() if s == "COMPLETED"),
        "failed": sorted(j for j, s in state.items() if s == "FAILED"),
        "skipped": sorted(j for j, s in state.items() if s == "SKIPPED"),
        "history": history,
        "total_ticks": tick,
    }
