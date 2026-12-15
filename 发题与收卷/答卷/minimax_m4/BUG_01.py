from decimal import Decimal, ROUND_HALF_UP, InvalidOperation


_MISSING = object()


def _to_decimal(value) -> Decimal:
    if isinstance(value, Decimal):
        return value
    if isinstance(value, bool):
        return Decimal(int(value))
    if isinstance(value, int):
        return Decimal(value)
    return Decimal(str(value))


def _round_half_up(value: Decimal) -> int:
    return int(value.quantize(Decimal(1), rounding=ROUND_HALF_UP))


class _LegacyBatchContext:
    def __init__(self, config: dict):
        self.rates = dict(config.get("rates") or {})
        raw_tiers = config.get("fee_tiers") or [(0, 0)]
        self.fee_tiers = sorted(
            ((int(item[0]), int(item[1])) for item in raw_tiers),
            key=lambda x: x[0],
        )
        self.platform_account = config.get("platform_account", "_platform")
        self.accounts: dict[str, int] = {}
        self.charges: dict[str, dict] = {}
        self.orders: dict[str, dict] = {}
        self.seen_events: set[str] = set()
        self.total_gross = 0
        self.total_refunded = 0
        self.platform_fee = 0

    # ---------- 基础工具 ----------

    def _credit(self, account: str, delta: int) -> None:
        self.accounts[account] = self.accounts.get(account, 0) + int(delta)

    def _pick_tier_bps(self, gross_cents: int) -> int:
        if not self.fee_tiers:
            return 0
        chosen = self.fee_tiers[0][1]
        best_threshold = None
        for threshold, bps in self.fee_tiers:
            if gross_cents >= threshold:
                if best_threshold is None or threshold >= best_threshold:
                    best_threshold = threshold
                    chosen = bps
        return chosen

    def _convert_to_cents(self, currency: str, amount) -> int:
        rate_raw = self.rates.get(currency, "1.0")
        try:
            rate = _to_decimal(rate_raw)
        except (InvalidOperation, ValueError, TypeError):
            rate = Decimal(1)
        try:
            val = _to_decimal(amount)
        except (InvalidOperation, ValueError, TypeError):
            return 0
        return _round_half_up(val * rate * Decimal(100))

    @staticmethod
    def _hamilton(net_cents: int, splits: list) -> list:
        """最大余数法（Hamilton）：返回 [(account, cents)]，总和严格等于 net_cents。"""
        n = len(splits)
        bases = []
        rems = []
        for _acc, bps in splits:
            prod = int(net_cents) * int(bps)
            bases.append(prod // 10000)
            rems.append(prod % 10000)
        leftover = int(net_cents) - sum(bases)
        order = sorted(range(n), key=lambda i: (-rems[i], i))
        if leftover > 0 and n > 0:
            for k in range(leftover):
                bases[order[k % n]] += 1
        elif leftover < 0 and n > 0:
            for k in range(-leftover):
                bases[order[n - 1 - (k % n)]] -= 1
        return [(splits[i][0], bases[i]) for i in range(n)]

    @staticmethod
    def _merge_parts(parts: list) -> dict:
        merged: dict[str, int] = {}
        for acc, val in parts:
            merged[acc] = merged.get(acc, 0) + int(val)
        return merged

    def _ensure_order(self, order_id: str) -> dict:
        if order_id not in self.orders:
            self.orders[order_id] = {
                "gross": 0,
                "refunded": 0,
                "fee_charged": 0,
                "fee_refunded": 0,
            }
        return self.orders[order_id]

    # ---------- 事件处理 ----------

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
        if fee > gross:
            fee = gross
        net = gross - fee
        parts = self._hamilton(net, splits)
        allocs = self._merge_parts(parts)
        for acc, part in allocs.items():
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
            "allocated": dict(allocs),
            "remaining_alloc": dict(allocs),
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
        is_final = eff_gross >= charge["remaining_gross"]

        if is_final:
            # 全额退尽：佣金退回原单剩余未退佣金，各方按剩余已分账金额原路冲销，
            # 保证订单净扣佣金与各方净得严格归零。
            ref_fee = charge["remaining_fee"]
            reversal = dict(charge["remaining_alloc"])
        else:
            # 部分退款：不得重走阶梯，按原单实际费率比例四舍五入。
            den = charge["gross"]
            num = charge["fee"] * eff_gross
            ref_fee = (2 * num + den) // (2 * den) if den > 0 else 0
            if ref_fee > charge["remaining_fee"]:
                ref_fee = charge["remaining_fee"]
            if ref_fee < 0:
                ref_fee = 0
            ref_net = eff_gross - ref_fee
            reversal = self._merge_parts(self._hamilton(ref_net, charge["splits"]))

        for acc, part in reversal.items():
            self._credit(acc, -part)
            charge["remaining_alloc"][acc] = (
                charge["remaining_alloc"].get(acc, 0) - part
            )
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
        if delta == 0:
            return
        self._credit(acc, delta)

    # ---------- 校验 ----------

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

    def _validate_splits(self, splits: list) -> bool:
        if not splits:
            return False
        total_bps = 0
        for item in splits:
            if len(item) != 2 or not item[0]:
                return False
            total_bps += int(item[1])
        return total_bps == 10000

    def _record_audit_entry(self, eid, etype, order_id, gross, fee) -> None:
        if not hasattr(self, "_audit_log"):
            self._audit_log = []
        self._audit_log.append((eid, etype, order_id, gross, fee))

    def process(self, events: list) -> None:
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
                    self._record_audit_entry(
                        eid, etype, ev["order_id"], self.total_gross, self.platform_fee
                    )
            elif etype == "REFUND":
                self._handle_refund(ev)
                self._record_audit_entry(
                    eid, etype, ev.get("order_id", ""), self.total_refunded, self.platform_fee
                )
            elif etype == "ADJUST":
                self._handle_adjust(ev)
                self._record_audit_entry(
                    eid, etype, ev.get("order_id", ""), 0, self.platform_fee
                )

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


def settle_billing_ledger(events: list, config: dict) -> dict:
    ctx = _LegacyBatchContext(config)
    ctx.process(events)
    return ctx.build_report()
