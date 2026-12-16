from collections import deque
from copy import deepcopy
from decimal import Decimal, ROUND_HALF_UP, localcontext
import hashlib
import heapq


def route_order_matching(events: list[dict]) -> dict:
    levels = {"BUY": {}, "SELL": {}}
    level_qty = {"BUY": {}, "SELL": {}}
    prices = {"BUY": [], "SELL": []}
    orders = {}
    trades = []
    cancelled = []

    def push_price(side, price):
        heapq.heappush(prices[side], -price if side == "BUY" else price)

    def best_price(incoming_side):
        opposite = "SELL" if incoming_side == "BUY" else "BUY"
        while prices[opposite]:
            price = -prices[opposite][0] if opposite == "BUY" else prices[opposite][0]
            if levels[opposite].get(price) and level_qty[opposite].get(price, 0) > 0:
                return price
            heapq.heappop(prices[opposite])
        return None

    def cancel_order(order):
        if not order["active"]:
            return
        order["active"] = False
        side, price = order["side"], order["price"]
        level_qty[side][price] = max(0, level_qty[side].get(price, 0) - order["visible"])
        order["visible"] = 0
        order["hidden"] = 0
        cancelled.append(order["order_id"])

    def add_resting(order_id, trader, side, price, quantity, peak):
        if quantity <= 0:
            return
        visible = min(quantity, peak) if peak is not None and peak > 0 else quantity
        order = {"order_id": order_id, "trader": trader, "side": side, "price": price,
                 "visible": visible, "hidden": quantity - visible,
                 "peak": peak if peak is not None and peak > 0 else 0, "active": True}
        orders[order_id] = order
        if price not in levels[side]:
            levels[side][price] = deque()
            level_qty[side][price] = 0
            push_price(side, price)
        levels[side][price].append(order)
        level_qty[side][price] += visible

    for event in events:
        kind = event.get("type")
        if kind == "CANCEL":
            order = orders.get(event.get("order_id", ""))
            if order is not None:
                cancel_order(order)
            continue
        if kind not in ("LIMIT", "ICEBERG"):
            continue
        order_id = event["order_id"]
        if order_id in orders:
            continue
        quantity = int(event.get("qty", 0))
        if quantity <= 0:
            continue
        side = event["side"]
        price = int(event["price"])
        peak = int(event["peak"]) if kind == "ICEBERG" else None
        opposite = "SELL" if side == "BUY" else "BUY"
        remaining = quantity
        while remaining:
            best = best_price(side)
            if best is None or (side == "BUY" and price < best) or (side == "SELL" and price > best):
                break
            queue = levels[opposite][best]
            while queue and remaining:
                head = queue[0]
                if not head["active"]:
                    queue.popleft()
                    continue
                if head["trader"] == event["trader"]:
                    queue.popleft()
                    cancel_order(head)
                    continue
                amount = min(remaining, head["visible"])
                head["visible"] -= amount
                level_qty[opposite][best] -= amount
                remaining -= amount
                trades.append({"buy_id": order_id if side == "BUY" else head["order_id"],
                               "sell_id": head["order_id"] if side == "BUY" else order_id,
                               "price": best, "qty": amount})
                if head["visible"] == 0:
                    queue.popleft()
                    if head["hidden"] > 0:
                        shown = min(head["hidden"], head["peak"])
                        head["hidden"] -= shown
                        head["visible"] = shown
                        queue.append(head)
                        level_qty[opposite][best] += shown
                    else:
                        head["active"] = False
            if not queue:
                levels[opposite].pop(best, None)
                level_qty[opposite].pop(best, None)
        if remaining:
            add_resting(order_id, event["trader"], side, price, remaining, peak)
    book = {
        "BUY": sorted(((price, qty) for price, qty in level_qty["BUY"].items() if qty > 0),
                      key=lambda item: -item[0]),
        "SELL": sorted(((price, qty) for price, qty in level_qty["SELL"].items() if qty > 0),
                       key=lambda item: item[0]),
    }
    resting = {order_id: {"side": order["side"], "price": order["price"],
                          "visible": order["visible"], "hidden": order["hidden"]}
               for order_id, order in orders.items() if order["active"]}
    return {"trades": trades, "book": book, "cancelled": cancelled, "resting": resting}
