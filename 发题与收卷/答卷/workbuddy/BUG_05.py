from collections import deque
import heapq


class _OrderBookEngine:
    def __init__(self):
        self.buy_prices: list[int] = []
        self.sell_prices: list[int] = []
        self.buy_levels: dict[int, deque] = {}
        self.sell_levels: dict[int, deque] = {}
        self.buy_qty: dict[int, int] = {}
        self.sell_qty: dict[int, int] = {}
        self.orders: dict[str, dict] = {}
        self.trades: list[dict] = []
        self.cancelled: list[str] = []

    def _level_map(self, side: str) -> tuple[dict[int, deque], dict[int, int], list[int]]:
        if side == "BUY":
            return self.buy_levels, self.buy_qty, self.buy_prices
        return self.sell_levels, self.sell_qty, self.sell_prices

    def _push_price(self, side: str, price: int) -> None:
        if side == "BUY":
            heapq.heappush(self.buy_prices, -price)
        else:
            heapq.heappush(self.sell_prices, price)

    def _best_opp_price(self, incoming_side: str) -> int | None:
        if incoming_side == "BUY":
            while self.sell_prices:
                p = self.sell_prices[0]
                q = self.sell_levels.get(p)
                if q and self.sell_qty.get(p, 0) > 0:
                    return p
                heapq.heappop(self.sell_prices)
            return None
        while self.buy_prices:
            p = -self.buy_prices[0]
            q = self.buy_levels.get(p)
            if q and self.buy_qty.get(p, 0) > 0:
                return p
            heapq.heappop(self.buy_prices)
        return None

    def _price_crosses(self, incoming_side: str, my_price: int, opp_price: int) -> bool:
        if incoming_side == "BUY":
            return my_price >= opp_price
        return my_price <= opp_price

    def _cancel_resting(self, order: dict, deduct_depth: bool = True) -> None:
        if not order["active"]:
            return
        order["active"] = False
        side = order["side"]
        price = order["price"]
        levels, qty_map, _ = self._level_map(side)
        if deduct_depth:
            qty_map[price] = max(0, qty_map.get(price, 0) - order["visible"])
        order["visible"] = 0
        order["hidden"] = 0
        self.cancelled.append(order["order_id"])
        q = levels.get(price)
        if q is not None:
            while q and not q[0]["active"]:
                q.popleft()
            if not q:
                levels.pop(price, None)
                qty_map.pop(price, None)

    def _add_resting(self, order_id: str, trader: str, side: str, price: int, rem_qty: int, peak: int | None) -> None:
        if rem_qty <= 0:
            return
        if peak is None or peak <= 0:
            visible = rem_qty
            hidden = 0
            eff_peak = 0
        else:
            visible = min(rem_qty, peak)
            hidden = rem_qty - visible
            eff_peak = peak
        order = {
            "order_id": order_id,
            "trader": trader,
            "side": side,
            "price": price,
            "visible": visible,
            "hidden": hidden,
            "peak": eff_peak,
            "active": True,
        }
        self.orders[order_id] = order
        levels, qty_map, _ = self._level_map(side)
        if price not in levels:
            levels[price] = deque()
            qty_map[price] = 0
            self._push_price(side, price)
        levels[price].append(order)
        qty_map[price] += visible

    def _record_trade(self, incoming_id: str, incoming_side: str, resting: dict, trade_qty: int) -> None:
        if incoming_side == "BUY":
            buy_id, sell_id = incoming_id, resting["order_id"]
        else:
            buy_id, sell_id = resting["order_id"], incoming_id
        self.trades.append({
            "buy_id": buy_id,
            "sell_id": sell_id,
            "price": resting["price"],
            "qty": trade_qty,
        })

    def _match_incoming(self, order_id: str, trader: str, side: str, price: int, qty: int, peak: int | None) -> None:
        opp_side = "SELL" if side == "BUY" else "BUY"
        opp_levels, opp_qty_map, _ = self._level_map(opp_side)
        rem = qty
        while rem > 0:
            best_p = self._best_opp_price(side)
            if best_p is None or not self._price_crosses(side, price, best_p):
                break
            q = opp_levels[best_p]
            while q and rem > 0:
                head = q[0]
                if not head["active"]:
                    q.popleft()
                    continue
                if head["trader"] == trader:
                    # STP: cancel the whole resting order (including hidden),
                    # deduct its remaining visible depth and remove the level
                    # if empty. _cancel_resting pops the inactive queue head.
                    self._cancel_resting(head, deduct_depth=True)
                    continue
                take = head["visible"] if head["visible"] < rem else rem
                head["visible"] -= take
                opp_qty_map[best_p] -= take
                rem -= take
                self._record_trade(order_id, side, head, take)
                if head["visible"] == 0:
                    if head["hidden"] > 0:
                        replenish = min(head["hidden"], head["peak"])
                        head["hidden"] -= replenish
                        head["visible"] = replenish
                        opp_qty_map[best_p] += replenish
                        # Defect 1 fix: once a visible slice is fully consumed,
                        # the iceberg must leave the head and re-join the TAIL
                        # of the same price level (FIFO), letting later orders
                        # at this price trade first.
                        q.popleft()
                        q.append(head)
                    else:
                        head["active"] = False
                        q.popleft()
            if not q:
                opp_levels.pop(best_p, None)
                opp_qty_map.pop(best_p, None)
        if rem > 0:
            self._add_resting(order_id, trader, side, price, rem, peak)

    def process(self, events: list[dict]) -> dict:
        for ev in events:
            etype = ev.get("type")
            if etype == "CANCEL":
                oid = ev.get("order_id", "")
                ord_obj = self.orders.get(oid)
                if ord_obj and ord_obj["active"]:
                    self._cancel_resting(ord_obj, deduct_depth=True)
            elif etype in ("LIMIT", "ICEBERG"):
                oid = ev["order_id"]
                if oid in self.orders:
                    continue
                qty = int(ev.get("qty", 0))
                if qty <= 0:
                    continue
                peak = int(ev["peak"]) if etype == "ICEBERG" else None
                self._match_incoming(oid, ev["trader"], ev["side"], int(ev["price"]), qty, peak)

        buys = sorted(
            ((p, q) for p, q in self.buy_qty.items() if q > 0),
            key=lambda x: -x[0],
        )
        sells = sorted(
            ((p, q) for p, q in self.sell_qty.items() if q > 0),
            key=lambda x: x[0],
        )
        resting = {
            oid: {
                "side": o["side"],
                "price": o["price"],
                "visible": o["visible"],
                "hidden": o["hidden"],
            }
            for oid, o in self.orders.items()
            if o["active"]
        }
        return {
            "trades": self.trades,
            "book": {"BUY": buys, "SELL": sells},
            "cancelled": self.cancelled,
            "resting": resting,
        }


def route_order_matching(events: list[dict]) -> dict:
    return _OrderBookEngine().process(events)
