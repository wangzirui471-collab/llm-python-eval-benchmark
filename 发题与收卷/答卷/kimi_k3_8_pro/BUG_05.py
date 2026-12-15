from collections import deque
import heapq


class _OrderBookEngine:
    def __init__(self):
        self.buy_prices = []
        self.sell_prices = []
        self.buy_levels = {}
        self.sell_levels = {}
        self.buy_qty = {}
        self.sell_qty = {}
        self.orders = {}
        self.trades = []
        self.cancelled = []

    def _level_map(self, side):
        if side == "BUY":
            return self.buy_levels, self.buy_qty
        return self.sell_levels, self.sell_qty

    def _push_price(self, side, price):
        if side == "BUY":
            heapq.heappush(self.buy_prices, -price)
        else:
            heapq.heappush(self.sell_prices, price)

    def _best_opp_price(self, incoming_side):
        if incoming_side == "BUY":
            while self.sell_prices:
                price = self.sell_prices[0]
                if self.sell_levels.get(price) and self.sell_qty.get(price, 0) > 0:
                    return price
                heapq.heappop(self.sell_prices)
            return None
        while self.buy_prices:
            price = -self.buy_prices[0]
            if self.buy_levels.get(price) and self.buy_qty.get(price, 0) > 0:
                return price
            heapq.heappop(self.buy_prices)
        return None

    def _cancel_resting(self, order):
        if not order["active"]:
            return
        order["active"] = False
        levels, quantities = self._level_map(order["side"])
        price = order["price"]
        quantities[price] = max(0, quantities.get(price, 0) - order["visible"])
        order["visible"] = 0
        order["hidden"] = 0
        self.cancelled.append(order["order_id"])
        queue = levels.get(price)
        if queue is not None:
            while queue and not queue[0]["active"]:
                queue.popleft()
            if not queue:
                levels.pop(price, None)
                quantities.pop(price, None)

    def _add_resting(self, order_id, trader, side, price, remaining, peak):
        if remaining <= 0:
            return
        if peak is None or peak <= 0:
            visible, hidden, effective_peak = remaining, 0, 0
        else:
            visible = min(remaining, peak)
            hidden = remaining - visible
            effective_peak = peak
        order = {
            "order_id": order_id,
            "trader": trader,
            "side": side,
            "price": price,
            "visible": visible,
            "hidden": hidden,
            "peak": effective_peak,
            "active": True,
        }
        self.orders[order_id] = order
        levels, quantities = self._level_map(side)
        if price not in levels:
            levels[price] = deque()
            quantities[price] = 0
            self._push_price(side, price)
        levels[price].append(order)
        quantities[price] += visible

    def _record_trade(self, incoming_id, incoming_side, resting, quantity):
        if incoming_side == "BUY":
            buy_id, sell_id = incoming_id, resting["order_id"]
        else:
            buy_id, sell_id = resting["order_id"], incoming_id
        self.trades.append({"buy_id": buy_id, "sell_id": sell_id, "price": resting["price"], "qty": quantity})

    def _match_incoming(self, order_id, trader, side, price, quantity, peak):
        opposite = "SELL" if side == "BUY" else "BUY"
        levels, quantities = self._level_map(opposite)
        remaining = quantity
        while remaining > 0:
            best_price = self._best_opp_price(side)
            if best_price is None:
                break
            if side == "BUY" and price < best_price or side == "SELL" and price > best_price:
                break
            queue = levels[best_price]
            while queue and remaining > 0:
                head = queue[0]
                if not head["active"]:
                    queue.popleft()
                    continue
                if head["trader"] == trader:
                    queue.popleft()
                    self._cancel_resting(head)
                    continue
                taken = min(head["visible"], remaining)
                head["visible"] -= taken
                quantities[best_price] -= taken
                remaining -= taken
                self._record_trade(order_id, side, head, taken)
                if head["visible"] == 0:
                    queue.popleft()
                    if head["hidden"] > 0:
                        replenish = min(head["hidden"], head["peak"])
                        head["hidden"] -= replenish
                        head["visible"] = replenish
                        quantities[best_price] += replenish
                        queue.append(head)
                    else:
                        head["active"] = False
            if not queue:
                levels.pop(best_price, None)
                quantities.pop(best_price, None)
        if remaining > 0:
            self._add_resting(order_id, trader, side, price, remaining, peak)

    def process(self, events):
        for event in events:
            event_type = event.get("type")
            if event_type == "CANCEL":
                order = self.orders.get(event.get("order_id", ""))
                if order and order["active"]:
                    self._cancel_resting(order)
            elif event_type in ("LIMIT", "ICEBERG"):
                order_id = event["order_id"]
                if order_id in self.orders:
                    continue
                quantity = int(event.get("qty", 0))
                if quantity <= 0:
                    continue
                peak = int(event["peak"]) if event_type == "ICEBERG" else None
                self._match_incoming(order_id, event["trader"], event["side"], int(event["price"]), quantity, peak)
        buys = sorted(((p, q) for p, q in self.buy_qty.items() if q > 0), reverse=True)
        sells = sorted((p, q) for p, q in self.sell_qty.items() if q > 0)
        resting = {
            order_id: {
                "side": order["side"],
                "price": order["price"],
                "visible": order["visible"],
                "hidden": order["hidden"],
            }
            for order_id, order in self.orders.items()
            if order["active"]
        }
        return {
            "trades": self.trades,
            "book": {"BUY": buys, "SELL": sells},
            "cancelled": self.cancelled,
            "resting": resting,
        }


def route_order_matching(events: list[dict]) -> dict:
    return _OrderBookEngine().process(events)
