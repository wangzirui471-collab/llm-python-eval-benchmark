from collections import deque
from copy import deepcopy
from decimal import Decimal, ROUND_HALF_UP, localcontext
import hashlib
import heapq


def settle_billing_ledger(events: list[dict], config: dict) -> dict:
    rates = dict(config.get("rates", {}))
    tiers = sorted(config.get("fee_tiers", [(0, 0)]), key=lambda x: x[0])
    platform = config.get("platform_account", "_platform")
    accounts = {}
    charges = {}
    orders = {}
    seen_events = set()
    total_gross = 0
    total_refunded = 0
    platform_fee = 0

    def convert(currency, amount):
        with localcontext() as context:
            context.prec = 60
            value = Decimal(str(amount)) * Decimal(str(rates.get(currency, "1.0"))) * 100
            return int(value.quantize(Decimal("1"), rounding=ROUND_HALF_UP))

    def fee_bps(gross):
        chosen = 0
        for threshold, bps in tiers:
            if gross >= threshold:
                chosen = bps
            else:
                break
        return chosen

    def credit(account, amount):
        accounts[account] = accounts.get(account, 0) + amount

    def hamilton(net, splits):
        if not splits:
            return []
        raw = [net * int(weight) for _, weight in splits]
        parts = [value // 10000 for value in raw]
        left = net - sum(parts)
        order = sorted(range(len(splits)), key=lambda i: (-(raw[i] % 10000), i))
        for i in order[:left]:
            parts[i] += 1
        return list(zip((account for account, _ in splits), parts))

    def order_state(order_id):
        return orders.setdefault(order_id, {"gross": 0, "refunded": 0,
                                            "fee_charged": 0, "fee_refunded": 0})

    for event in events:
        if not isinstance(event, dict):
            continue
        event_id = event.get("event_id")
        kind = event.get("type")
        if not event_id or kind not in ("CHARGE", "REFUND", "ADJUST"):
            continue
        if kind in ("CHARGE", "REFUND") and not event.get("order_id"):
            continue
        if "amount" not in event or event_id in seen_events:
            continue
        seen_events.add(event_id)
        if kind == "CHARGE":
            splits = event.get("splits") or []
            if not splits:
                continue
            try:
                valid = all(len(item) == 2 and item[0] for item in splits)
                total_bps = sum(int(item[1]) for item in splits) if valid else 0
            except (TypeError, ValueError):
                valid = False
                total_bps = 0
            if not valid or total_bps != 10000:
                continue
            gross = convert(event["currency"], event["amount"])
            if gross <= 0:
                continue
            fee = (gross * fee_bps(gross) + 5000) // 10000
            net = gross - fee
            parts = hamilton(net, splits)
            for account, amount in parts:
                credit(account, amount)
            credit(platform, fee)
            platform_fee += fee
            total_gross += gross
            state = order_state(event["order_id"])
            state["gross"] += gross
            state["fee_charged"] += fee
            charges[event_id] = {
                "order_id": event["order_id"], "gross": gross, "fee": fee,
                "remaining_gross": gross, "remaining_fee": fee, "splits": list(splits),
            }
        elif kind == "REFUND":
            charge = charges.get(event.get("parent_id", ""))
            if charge is None:
                continue
            requested = convert(event["currency"], event["amount"])
            if requested <= 0 or charge["remaining_gross"] <= 0:
                continue
            effective = min(requested, charge["remaining_gross"])
            if charge["remaining_gross"] - effective == 0:
                refund_fee = charge["remaining_fee"]
            else:
                numerator = 2 * effective * charge["fee"]
                refund_fee = (numerator + charge["gross"]) // (2 * charge["gross"])
                refund_fee = min(refund_fee, charge["remaining_fee"])
            refund_net = effective - refund_fee
            for account, amount in hamilton(refund_net, charge["splits"]):
                credit(account, -amount)
            credit(platform, -refund_fee)
            charge["remaining_gross"] -= effective
            charge["remaining_fee"] -= refund_fee
            platform_fee -= refund_fee
            total_refunded += effective
            state = order_state(charge["order_id"])
            state["refunded"] += effective
            state["fee_refunded"] += refund_fee
        else:
            account = event.get("account")
            if not account:
                continue
            credit(account, convert(event.get("currency", "CNY"), event["amount"]))
    return {
        "accounts": {key: value for key, value in accounts.items() if key != platform},
        "platform_fee": platform_fee,
        "total_gross": total_gross,
        "total_refunded": total_refunded,
        "order_states": {key: orders[key] for key in sorted(orders)},
    }
