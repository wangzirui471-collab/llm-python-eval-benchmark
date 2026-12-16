def replay_event_store(snapshot: dict | None, events: list[dict], max_reorder_window: int) -> dict:
    last_seq = 0
    balances: dict[str, int] = {}
    seen_keys: set[str] = set()
    if isinstance(snapshot, dict):
        last_seq = int(snapshot.get("last_seq", 0))
        for acct, val in (snapshot.get("balances") or {}).items():
            balances[str(acct)] = int(val)
        for k in (snapshot.get("seen_keys") or []):
            ks = str(k).strip()
            if ks:
                seen_keys.add(ks)

    applied_seqs: list[int] = []
    deduped_keys: list[str] = []
    rejected_seqs: list[int] = []
    pending_buffer: dict[int, dict] = {}

    def apply_ordered(ev: dict) -> None:
        nonlocal last_seq
        seq = int(ev["seq"])
        key = str(ev.get("idempotency_key", "")).strip()
        acct = str(ev.get("account", "")).strip()
        delta = int(ev.get("delta", 0))
        kind = str(ev.get("kind", "")).strip().upper()
        if key and key in seen_keys:
            deduped_keys.append(key)
            last_seq = seq
            return
        if key:
            seen_keys.add(key)
        cur_bal = balances.get(acct, 0)
        accepted = True
        if kind == "DEPOSIT":
            if delta >= 0:
                balances[acct] = cur_bal + delta
            else:
                accepted = False
        elif kind == "WITHDRAW":
            if delta < 0 and cur_bal + delta >= 0:
                balances[acct] = cur_bal + delta
            else:
                accepted = False
        elif kind == "ADJUST":
            balances[acct] = cur_bal + delta
        else:
            accepted = False
        applied_seqs.append(seq)
        if not accepted:
            rejected_seqs.append(seq)
        last_seq = seq

    for ev in events or []:
        if not isinstance(ev, dict) or "seq" not in ev:
            continue
        try:
            seq = int(ev["seq"])
        except (TypeError, ValueError):
            continue
        if seq <= last_seq:
            key = str(ev.get("idempotency_key", "")).strip()
            if key and key in seen_keys:
                deduped_keys.append(key)
            continue
        if seq == last_seq + 1:
            apply_ordered(ev)
            while (last_seq + 1) in pending_buffer:
                nxt = pending_buffer.pop(last_seq + 1)
                apply_ordered(nxt)
        else:
            if seq not in pending_buffer:
                pending_buffer[seq] = ev

    return {
        "last_seq": last_seq,
        "balances": {k: balances[k] for k in sorted(balances)},
        "applied_seqs": applied_seqs,
        "deduped_keys": deduped_keys,
        "rejected_seqs": rejected_seqs,
        "stalled_seqs": sorted(pending_buffer.keys()),
    }
