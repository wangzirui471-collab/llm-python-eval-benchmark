class _EventJournalState:
    def __init__(self, snapshot):
        self.last_seq = 0
        self.balances = {}
        self.seen_keys = set()
        self.applied_seqs = []
        self.deduped_keys = []
        self.rejected_seqs = []
        self.pending_buffer = {}
        if snapshot:
            self.last_seq = int(snapshot.get("last_seq", 0))
            for account, value in (snapshot.get("balances", {}) or {}).items():
                self.balances[str(account)] = int(value)
            self.seen_keys = {str(key).strip() for key in (snapshot.get("seen_keys", []) or [])}

    def _record_stale_event(self, event):
        key = str(event.get("idempotency_key", "")).strip()
        if key and key in self.seen_keys:
            self.deduped_keys.append(key)

    def _apply_ordered_event(self, event):
        seq = int(event["seq"])
        key = str(event.get("idempotency_key", "")).strip()
        account = str(event.get("account", "")).strip()
        delta = int(event.get("delta", 0))
        kind = str(event.get("kind", "")).strip().upper()
        if key and key in self.seen_keys:
            self.deduped_keys.append(key)
            self.last_seq = seq
            return
        if key:
            self.seen_keys.add(key)
        current = self.balances.get(account, 0)
        accepted = True
        if kind == "DEPOSIT":
            if delta >= 0:
                self.balances[account] = current + delta
            else:
                accepted = False
        elif kind == "WITHDRAW":
            if delta < 0 and current + delta >= 0:
                self.balances[account] = current + delta
            else:
                accepted = False
        elif kind == "ADJUST":
            self.balances[account] = current + delta
        else:
            accepted = False
        self.applied_seqs.append(seq)
        if not accepted:
            self.rejected_seqs.append(seq)
        self.last_seq = seq

    def _drain_contiguous(self):
        while self.last_seq + 1 in self.pending_buffer:
            event = self.pending_buffer.pop(self.last_seq + 1)
            self._apply_ordered_event(event)

    def process_event(self, event):
        seq = int(event.get("seq", 0))
        if seq <= self.last_seq:
            self._record_stale_event(event)
            return
        if seq == self.last_seq + 1:
            self._apply_ordered_event(event)
            self._drain_contiguous()
        elif seq not in self.pending_buffer:
            self.pending_buffer[seq] = event

    def export_state(self):
        return {
            "last_seq": self.last_seq,
            "balances": {key: self.balances[key] for key in sorted(self.balances)},
            "applied_seqs": list(self.applied_seqs),
            "deduped_keys": list(self.deduped_keys),
            "rejected_seqs": list(self.rejected_seqs),
            "stalled_seqs": sorted(self.pending_buffer),
        }


def replay_event_store(snapshot: dict | None, events: list[dict], max_reorder_window: int) -> dict:
    journal = _EventJournalState(snapshot)
    for event in events or []:
        if not isinstance(event, dict) or "seq" not in event:
            continue
        try:
            int(event["seq"])
        except (TypeError, ValueError):
            continue
        journal.process_event(event)
    return journal.export_state()
