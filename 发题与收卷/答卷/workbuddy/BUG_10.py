class _EventJournalState:
    def __init__(self, snapshot):
        self.last_seq = 0
        self.balances = {}
        self.seen_keys = set()
        self.applied_seqs = []
        self.deduped_keys = []
        self.rejected_seqs = []
        self.pending_buffer = {}
        self._restore(snapshot)

    def _restore(self, snapshot):
        if not snapshot:
            return
        self.last_seq = int(snapshot.get("last_seq", 0))
        raw_bal = snapshot.get("balances", {}) or {}
        # Copy balances into a NEW dict; never mutate the input snapshot.
        for acct, val in raw_bal.items():
            self.balances[str(acct)] = int(val)
        # Defect fix: inherit the full set of idempotency keys from the
        # snapshot so retried events with an old key are still deduped.
        for key in snapshot.get("seen_keys", []) or []:
            k = str(key).strip()
            if k:
                self.seen_keys.add(k)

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
        # Only ever advance across gap-free consecutive sequence numbers.
        # Never skip a missing seq, regardless of how large the backlog is.
        while (self.last_seq + 1) in self.pending_buffer:
            nxt = self.pending_buffer.pop(self.last_seq + 1)
            self._apply_ordered_event(nxt)

    def process_event(self, ev, window_limit):
        seq = int(ev.get("seq", 0))
        if seq <= self.last_seq:
            self._record_stale_event(ev)
            return
        if seq == self.last_seq + 1:
            self._apply_ordered_event(ev)
            self._drain_contiguous()
        else:
            # Future/out-of-order event: buffer it (first delivery wins).
            # max_reorder_window is only a hint; exceeding it must NOT force
            # application across a gap.
            if seq not in self.pending_buffer:
                self.pending_buffer[seq] = ev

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


def replay_event_store(snapshot: dict | None, events: list[dict], max_reorder_window: int) -> dict:
    journal = _EventJournalState(snapshot)
    limit = _normalize_window_limit(max_reorder_window)
    stream = _sanitize_event_stream(events)
    for ev in stream:
        journal.process_event(ev, limit)
    return journal.export_state()
