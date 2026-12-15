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
        if not snapshot or not isinstance(snapshot, dict):
            return
        try:
            self.last_seq = int(snapshot.get("last_seq", 0))
        except (TypeError, ValueError):
            self.last_seq = 0
        raw_bal = snapshot.get("balances", {}) or {}
        if isinstance(raw_bal, dict):
            for acct, val in raw_bal.items():
                try:
                    self.balances[str(acct)] = int(val)
                except (TypeError, ValueError):
                    self.balances[str(acct)] = 0
        # 缺陷 1 修复：快照的幂等集合必须全量继承，
        # 否则重试事件（更高 seq 但 key 已记录）会被重复入账。
        self.seen_keys = set()
        raw_keys = snapshot.get("seen_keys", []) or []
        if isinstance(raw_keys, (list, tuple, set)):
            for k in raw_keys:
                ks = str(k).strip()
                if ks:
                    self.seen_keys.add(ks)

    def _record_stale_event(self, ev):
        key = str(ev.get("idempotency_key", "")).strip()
        if key and key in self.seen_keys:
            self.deduped_keys.append(key)

    def _apply_ordered_event(self, ev):
        seq = int(ev["seq"])
        key = str(ev.get("idempotency_key", "")).strip()
        acct = str(ev.get("account", "")).strip()
        try:
            delta = int(ev.get("delta", 0))
        except (TypeError, ValueError):
            delta = 0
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

    def process_event(self, ev):
        try:
            seq = int(ev.get("seq", 0))
        except (TypeError, ValueError):
            return
        if seq <= self.last_seq:
            self._record_stale_event(ev)
            return
        if seq == self.last_seq + 1:
            self._apply_ordered_event(ev)
            self._drain_contiguous()
            return
        # 缺陷 2 修复：乱序事件只进待定缓冲区，绝不因积压超过 max_reorder_window
        # 就越过缺口强行应用高序号事件（那会破坏严格无缺口连续重放）。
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


def replay_event_store(snapshot, events: list, max_reorder_window: int) -> dict:
    journal = _EventJournalState(snapshot)
    _normalize_window_limit(max_reorder_window)
    stream = _sanitize_event_stream(events)
    for ev in stream:
        journal.process_event(ev)
    return journal.export_state()
