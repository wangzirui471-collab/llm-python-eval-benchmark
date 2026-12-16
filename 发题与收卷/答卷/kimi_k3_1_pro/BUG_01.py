from decimal import Decimal, ROUND_HALF_UP


class _LegacyBatchContext:
    def __init__(self, config: dict):
        self.rates = dict(config.get("rates", {}))
        self.fee_tiers = sorted(config.get("fee_tiers", [(0, 0)]), key=lambda x: x[0])
        self.platform_account = config.get("platform_account", "_platform")
        self.accounts = {}
        self.charges = {}
        self.orders = {}
        self.seen_events = set()
        self.total_gross = 0
        self.total_refunded = 0
        self.platform_fee = 0

    def _credit(self, account, delta):
        self.accounts[account] = self.accounts.get(account, 0) + delta

    def _pick_tier_bps(self, gross_cents):
        chosen = self.fee_tiers[0][1] if self.fee_tiers else 0
        for threshold, bps in self.fee_tiers:
            if gross_cents >= threshold:
                chosen = bps
            else:
                break
        return chosen

    def _convert_to_cents(self, currency, amount):
        rate = Decimal(str(self.rates.get(currency, "1.0")))
        value = Decimal(str(amount))
        return int((value * rate * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))

    def _split_amount(self, amount, splits):
        parts = []
        remainders = []
        used = 0
        for index, (account, bps) in enumerate(splits):
            raw = amount * bps
            share = raw // 10000
            parts.append(share)
            used += share
            remainders.append((raw % 10000, -index, index))
        for _, _, index in sorted(remainders, reverse=True)[:amount - used]:
            parts[index] += 1
        return parts

    def _ensure_order(self, order_id):
        if order_id not in self.orders:
            self.orders[order_id] = {
                "gross": 0,
                "refunded": 0,
                "fee_charged": 0,
                "fee_refunded": 0,
            }
        return self.orders[order_id]

    def _handle_charge(self, event):
        event_id = event["event_id"]
        order_id = event["order_id"]
        splits = list(event.get("splits") or [])
        if not splits:
            return
        gross = self._convert_to_cents(event["currency"], event["amount"])
        if gross <= 0:
            return
        bps = self._pick_tier_bps(gross)
        fee = (gross * bps + 5000) // 10000
        net = gross - fee
        parts = self._split_amount(net, splits)
        for (account, _), part in zip(splits, parts):
            self._credit(account, part)
        self._credit(self.platform_account, fee)
        self.platform_fee += fee
        self.total_gross += gross
        state = self._ensure_order(order_id)
        state["gross"] += gross
        state["fee_charged"] += fee
        self.charges[event_id] = {
            "order_id": order_id,
            "gross": gross,
            "remaining_gross": gross,
            "fee": fee,
            "remaining_fee": fee,
            "splits": splits,
            "remaining_parts": parts,
        }

    def _handle_refund(self, event):
        charge = self.charges.get(event.get("parent_id", ""))
        if charge is None:
            return
        requested = self._convert_to_cents(event["currency"], event["amount"])
        if requested <= 0 or charge["remaining_gross"] <= 0:
            return
        effective = min(requested, charge["remaining_gross"])
        is_full = effective == charge["remaining_gross"]
        if is_full:
            refund_fee = charge["remaining_fee"]
            parts = list(charge["remaining_parts"])
        else:
            original_gross = charge["gross"]
            refund_fee = (2 * effective * charge["fee"] + original_gross) // (2 * original_gross)
            refund_fee = min(refund_fee, charge["remaining_fee"])
            refund_net = effective - refund_fee
            parts = self._split_amount(refund_net, charge["splits"])
        refund_net = effective - refund_fee
        for index, (account, _) in enumerate(charge["splits"]):
            self._credit(account, -parts[index])
            charge["remaining_parts"][index] -= parts[index]
        self._credit(self.platform_account, -refund_fee)
        charge["remaining_gross"] -= effective
        charge["remaining_fee"] -= refund_fee
        self.platform_fee -= refund_fee
        self.total_refunded += effective
        state = self._ensure_order(charge["order_id"])
        state["refunded"] += effective
        state["fee_refunded"] += refund_fee

    def _handle_adjust(self, event):
        account = event.get("account")
        if not account:
            return
        delta = self._convert_to_cents(event.get("currency", "CNY"), event["amount"])
        self._credit(account, delta)

    def _validate_event_shape(self, event):
        if not isinstance(event, dict):
            return False
        event_id = event.get("event_id")
        event_type = event.get("type")
        if not event_id or event_type not in ("CHARGE", "REFUND", "ADJUST"):
            return False
        if event_type in ("CHARGE", "REFUND") and not event.get("order_id"):
            return False
        return "amount" in event

    def _validate_splits(self, splits):
        if not splits:
            return False
        total = 0
        try:
            for item in splits:
                if len(item) != 2 or not item[0]:
                    return False
                total += int(item[1])
        except (TypeError, ValueError):
            return False
        return total == 10000

    def process(self, events):
        for event in events:
            if not self._validate_event_shape(event):
                continue
            event_id = event["event_id"]
            if event_id in self.seen_events:
                continue
            self.seen_events.add(event_id)
            event_type = event["type"]
            if event_type == "CHARGE":
                if self._validate_splits(event.get("splits") or []):
                    self._handle_charge(event)
            elif event_type == "REFUND":
                self._handle_refund(event)
            else:
                self._handle_adjust(event)

    def build_report(self):
        accounts = {k: v for k, v in self.accounts.items() if k != self.platform_account}
        orders = {order_id: dict(state) for order_id, state in self.orders.items()}
        return {
            "accounts": accounts,
            "platform_fee": self.platform_fee,
            "total_gross": self.total_gross,
            "total_refunded": self.total_refunded,
            "order_states": orders,
        }


def settle_billing_ledger(events: list[dict], config: dict) -> dict:
    context = _LegacyBatchContext(config)
    context.process(events)
    return context.build_report()
