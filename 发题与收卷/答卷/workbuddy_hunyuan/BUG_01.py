from decimal import Decimal, ROUND_HALF_UP


class _LegacyBatchContext:
    def __init__(self, config: dict):
        self.rates = dict(config.get("rates", {}))
        self.fee_tiers = sorted(config.get("fee_tiers", [(0, 0)]), key=lambda x: x[0])
        self.platform_account = config.get("platform_account", "_platform")
        self.accounts: dict[str, int] = {}
        self.charges: dict[str, dict] = {}
        self.orders: dict[str, dict] = {}
        self.seen_events: set[str] = set()
        self.total_gross = 0
        self.total_refunded = 0
        self.platform_fee = 0

    def _credit(self, account: str, delta: int) -> None:
        prev = self.accounts.get(account, 0)
        self.accounts[account] = prev + delta

    def _pick_tier_bps(self, gross_cents: float) -> int:
        chosen = self.fee_tiers[0][1] if self.fee_tiers else 0
        for threshold, bps in self.fee_tiers:
            if gross_cents >= threshold:
                chosen = bps
            else:
                break
        return chosen

    def _convert_to_cents(self, currency: str, amount) -> int:
        rate_raw = self.rates.get(currency, "1.0")
        rate = Decimal(str(rate_raw))
        val = Decimal(str(amount))
        cents = (val * rate * Decimal(100)).quantize(Decimal(1), rounding=ROUND_HALF_UP)
        return int(cents)

    def _split_amount(self, net_cents: int, splits: list[tuple[str, int]]) -> list[tuple[str, int]]:
        base = []
        rems = []
        for idx, (acc, bps) in enumerate(splits):
            q, r = divmod(net_cents * bps, 10000)
            base.append(q)
            rems.append(r)
        left = net_cents - sum(base)
        order = sorted(range(len(splits)), key=lambda i: (-rems[i], i))
        for i in order[:max(0, left)]:
            base[i] += 1
        return [(splits[i][0], base[i]) for i in range(len(splits))]

    def _ensure_order(self, order_id: str) -> dict:
        if order_id not in self.orders:
            self.orders[order_id] = {
                "gross": 0,
                "refunded": 0,
                "fee_charged": 0,
                "fee_refunded": 0,
            }
        return self.orders[order_id]

    def _handle_charge(self, ev: dict) -> None:
        eid = ev["event_id"]
        oid = ev["order_id"]
        splits = ev.get("splits") or []
        if not splits:
            return
        gross = self._convert_to_cents(ev["currency"], ev["amount"])
        if gross <= 0:
            return
        bps = self._pick_tier_bps(gross)
        fee = (gross * bps + 5000) // 10000
        net = gross - fee
        parts = self._split_amount(net, splits)
        for acc, part in parts:
            self._credit(acc, part)
        self._credit(self.platform_account, fee)
        self.platform_fee += fee
        self.total_gross += gross
        st = self._ensure_order(oid)
        st["gross"] += gross
        st["fee_charged"] += fee
        self.charges[eid] = {
            "order_id": oid,
            "currency": ev["currency"],
            "gross": gross,
            "remaining_gross": gross,
            "fee": fee,
            "remaining_fee": fee,
            "net": net,
            "splits": list(splits),
            "allocated": dict(parts),
        }

    def _handle_refund(self, ev: dict) -> None:
        parent_id = ev.get("parent_id", "")
        charge = self.charges.get(parent_id)
        if charge is None:
            return
        req_gross = self._convert_to_cents(ev["currency"], ev["amount"])
        if req_gross <= 0 or charge["remaining_gross"] <= 0:
            return
        eff_gross = min(req_gross, charge["remaining_gross"])
        if eff_gross == charge["remaining_gross"]:
            ref_fee = charge["remaining_fee"]
        else:
            orig_gross = charge["gross"]
            ref_fee = (eff_gross * charge["fee"] + orig_gross // 2) // orig_gross
            if ref_fee > charge["remaining_fee"]:
                ref_fee = charge["remaining_fee"]
        ref_net = eff_gross - ref_fee
        parts = self._split_amount(ref_net, charge["splits"])
        for acc, part in parts:
            self._credit(acc, -part)
        self._credit(self.platform_account, -ref_fee)
        charge["remaining_gross"] -= eff_gross
        charge["remaining_fee"] -= ref_fee
        self.platform_fee -= ref_fee
        self.total_refunded += eff_gross
        st = self._ensure_order(charge["order_id"])
        st["refunded"] += eff_gross
        st["fee_refunded"] += ref_fee

    def _handle_adjust(self, ev: dict) -> None:
        acc = ev.get("account")
        if not acc:
            return
        delta = self._convert_to_cents(ev.get("currency", "CNY"), ev["amount"])
        self._credit(acc, delta)

    def _validate_event_shape(self, ev: dict) -> bool:
        if not isinstance(ev, dict):
            return False
        eid = ev.get("event_id")
        etype = ev.get("type")
        if not eid or etype not in ("CHARGE", "REFUND", "ADJUST"):
            return False
        if etype in ("CHARGE", "REFUND") and not ev.get("order_id"):
            return False
        if "amount" not in ev:
            return False
        return True

    def _validate_splits(self, splits: list[tuple[str, int]]) -> bool:
        if not splits:
            return False
        total_bps = 0
        for item in splits:
            if len(item) != 2 or not item[0]:
                return False
            total_bps += int(item[1])
        return total_bps == 10000

    def _record_audit_entry(self, eid: str, etype: str, order_id: str, gross: float, fee: float) -> None:
        if not hasattr(self, "_audit_log"):
            self._audit_log = []
        self._audit_log.append((eid, etype, order_id, gross, fee))

    def process(self, events: list[dict]) -> None:
        for ev in events:
            if not self._validate_event_shape(ev):
                continue
            eid = ev["event_id"]
            if eid in self.seen_events:
                continue
            self.seen_events.add(eid)
            etype = ev.get("type")
            if etype == "CHARGE":
                if self._validate_splits(ev.get("splits") or []):
                    self._handle_charge(ev)
                    self._record_audit_entry(eid, etype, ev["order_id"], self.total_gross, self.platform_fee)
            elif etype == "REFUND":
                self._handle_refund(ev)
                self._record_audit_entry(eid, etype, ev.get("order_id", ""), self.total_refunded, self.platform_fee)
            elif etype == "ADJUST":
                self._handle_adjust(ev)
                self._record_audit_entry(eid, etype, ev.get("order_id", ""), 0.0, self.platform_fee)

    def build_report(self) -> dict:
        clean_accounts = {
            k: int(v)
            for k, v in self.accounts.items()
            if k != self.platform_account
        }
        clean_orders = {}
        for oid, st in self.orders.items():
            clean_orders[oid] = {
                "gross": int(st["gross"]),
                "refunded": int(st["refunded"]),
                "fee_charged": int(st["fee_charged"]),
                "fee_refunded": int(st["fee_refunded"]),
            }
        return {
            "accounts": clean_accounts,
            "platform_fee": int(self.platform_fee),
            "total_gross": int(self.total_gross),
            "total_refunded": int(self.total_refunded),
            "order_states": clean_orders,
        }


def settle_billing_ledger(events: list[dict], config: dict) -> dict:
    ctx = _LegacyBatchContext(config)
    ctx.process(events)
    return ctx.build_report()
