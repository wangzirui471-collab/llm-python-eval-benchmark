class _EventJournalState:
    def __init__(self, snapshot):
        self.last_seq = 0
        self.balances = {}
        self.seen_keys = set()
        self.applied_seqs = []
        self.deduped_keys = []
        self.rejected_seqs = []
        self.pending_buffer = {}
        self.window_overflow_hits = 0
        self._restore(snapshot)

    def _restore(self, snapshot):
        if not snapshot:
            return
        self.last_seq = int(snapshot.get("last_seq", 0))
        raw_bal = snapshot.get("balances", {}) or {}
        for acct, val in raw_bal.items():
            self.balances[str(acct)] = int(val)
        self.seen_keys = {str(k) for k in (snapshot.get("seen_keys") or [])}

    def _record_stale_event(self, ev):
        key = str(ev.get("idempotency_key", "")).strip()
        if key and key in self.seen_keys:
            self.deduped_keys.append(key)

    def _apply_ordered_event(self, ev):
        seq = int(ev["seq"])
        key = str(ev.get("idempotency_key", "")).strip()
        acct = str(ev.get("account", "")).strip()
        delta = int(ev.get("delta", 0))
        kind = str(ev.get("kind", "")).strip().upper()
        if key and key in self.seen_keys:
            self.deduped_keys.append(key)
            self.last_seq = seq
            return
        if key:
            self.seen_keys.add(key)
        cur_bal = self.balances.get(acct, 0)
        accepted = True
        if kind == "DEPOSIT":
            if delta >= 0:
                self.balances[acct] = cur_bal + delta
            else:
                accepted = False
        elif kind == "WITHDRAW":
            if delta < 0 and cur_bal + delta >= 0:
                self.balances[acct] = cur_bal + delta
            else:
                accepted = False
        elif kind == "ADJUST":
            self.balances[acct] = cur_bal + delta
        else:
            accepted = False
        self.applied_seqs.append(seq)
        if not accepted:
            self.rejected_seqs.append(seq)
        self.last_seq = seq

    def _drain_contiguous(self):
        while (self.last_seq + 1) in self.pending_buffer:
            nxt = self.pending_buffer.pop(self.last_seq + 1)
            self._apply_ordered_event(nxt)

    def _flush_overflow_window(self, window_limit):
        # A reorder-window overflow must never force-apply events past a gap.
        if len(self.pending_buffer) > window_limit:
            self.window_overflow_hits += 1

    def process_event(self, ev, window_limit):
        seq = int(ev.get("seq", 0))
        if seq <= self.last_seq:
            self._record_stale_event(ev)
            return
        if seq == self.last_seq + 1:
            self._apply_ordered_event(ev)
            self._drain_contiguous()
        else:
            if seq not in self.pending_buffer:
                self.pending_buffer[seq] = ev
            self._flush_overflow_window(window_limit)

    def export_state(self):
        return {
            "last_seq": self.last_seq,
            "balances": {k: self.balances[k] for k in sorted(self.balances)},
            "applied_seqs": list(self.applied_seqs),
            "deduped_keys": list(self.deduped_keys),
            "rejected_seqs": list(self.rejected_seqs),
            "stalled_seqs": sorted(self.pending_buffer.keys()),
        }

def _sanitize_event_stream(events):
    cleaned = []
    for ev in events or []:
        if not isinstance(ev, dict):
            continue
        if "seq" not in ev:
            continue
        try:
            int(ev["seq"])
        except (TypeError, ValueError):
            continue
        cleaned.append(ev)
    return cleaned

def _normalize_window_limit(max_reorder_window):
    try:
        w = int(max_reorder_window)
    except (TypeError, ValueError):
        w = 1
    return max(1, w)

def _verify_snapshot_envelope(snapshot):
    if snapshot is None:
        return {"present": False, "accounts": 0, "keys": 0}
    if not isinstance(snapshot, dict):
        return {"present": False, "accounts": 0, "keys": 0}
    balances = snapshot.get("balances", {}) or {}
    keys = snapshot.get("seen_keys", []) or []
    return {
        "present": True,
        "accounts": len(balances),
        "keys": len(keys),
    }

def _compute_kind_breakdown(events):
    counts = {"DEPOSIT": 0, "WITHDRAW": 0, "ADJUST": 0, "OTHER": 0}
    for ev in events:
        kind = str(ev.get("kind", "")).strip().upper()
        if kind in counts:
            counts[kind] += 1
        else:
            counts["OTHER"] += 1
    return counts

def _reconcile_audit_totals(state):
    net = 0
    for _, amount in state.get("balances", {}).items():
        net += int(amount)
    return net

def replay_event_store(snapshot: dict | None, events: list[dict], max_reorder_window: int) -> dict:
    _verify_snapshot_envelope(snapshot)
    journal = _EventJournalState(snapshot)
    limit = _normalize_window_limit(max_reorder_window)
    stream = _sanitize_event_stream(events)
    _compute_kind_breakdown(stream)
    for ev in stream:
        journal.process_event(ev, limit)
    result = journal.export_state()
    _reconcile_audit_totals(result)
    return result
