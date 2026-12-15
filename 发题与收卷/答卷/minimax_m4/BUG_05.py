from collections import deque
import heapq


class _OrderBookEngine:
    def __init__(self):
        self.buy_prices: list = []
        self.sell_prices: list = []
        self.buy_levels: dict = {}
        self.sell_levels: dict = {}
        self.buy_qty: dict = {}
        self.sell_qty: dict = {}
        self.orders: dict = {}
        self.trades: list = []
        self.cancelled: list = []

    # ---------- 档位辅助 ----------

    def _level_map(self, side: str) -> tuple:
        if side == "BUY":
            return self.buy_levels, self.buy_qty, self.buy_prices
        return self.sell_levels, self.sell_qty, self.sell_prices

    def _push_price(self, side: str, price: int) -> None:
        if side == "BUY":
            heapq.heappush(self.buy_prices, -price)
        else:
            heapq.heappush(self.sell_prices, price)

    def _best_opp_price(self, incoming_side: str):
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

    @staticmethod
    def _price_crosses(incoming_side: str, my_price: int, opp_price: int) -> bool:
        if incoming_side == "BUY":
            return my_price >= opp_price
        return my_price <= opp_price

    def _drop_level_if_empty(self, side: str, price: int) -> None:
        levels, qty_map, _ = self._level_map(side)
        q = levels.get(price)
        if q is not None:
            while q and not q[0]["active"]:
                q.popleft()
            if not q:
                levels.pop(price, None)
                qty_map.pop(price, None)

    # ---------- 挂单 / 撤单 ----------

    def _cancel_resting(self, order: dict, deduct_depth: bool = True) -> None:
        if not order["active"]:
            return
        order["active"] = False
        side = order["side"]
        price = order["price"]
        levels, qty_map, _ = self._level_map(side)
        if deduct_depth:
            # 缺陷 2 修复：撤单必须同步扣减该价格档位的公开汇总深度 level_qty，
            # 否则自成交保护（STP）撤单后档位深度会被虚增。
            qty_map[price] = max(0, qty_map.get(price, 0) - order["visible"])
        order["visible"] = 0
        order["hidden"] = 0
        self.cancelled.append(order["order_id"])
        self._drop_level_if_empty(side, price)

    def _add_resting(self, order_id: str, trader: str, side: str, price: int, rem_qty: int, peak) -> None:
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

    # ---------- 撮合 ----------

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

    def _match_incoming(self, order_id: str, trader: str, side: str, price: int, qty: int, peak) -> None:
        opp_side = "SELL" if side == "BUY" else "BUY"
        opp_levels, opp_qty_map, _ = self._level_map(opp_side)
        rem = qty
        while rem > 0:
            best_p = self._best_opp_price(side)
            if best_p is None or not self._price_crosses(side, price, best_p):
                break
            q = opp_levels.get(best_p)
            if not q:
                opp_levels.pop(best_p, None)
                opp_qty_map.pop(best_p, None)
                continue
            while q and rem > 0:
                head = q[0]
                if not head["active"]:
                    q.popleft()
                    continue
                if head["trader"] == trader:
                    # 自成交保护：整单（含 hidden）作废，并从档位深度中准确扣除其剩余可见量
                    q.popleft()
                    self._cancel_resting(head, deduct_depth=True)
                    continue
                take = head["visible"] if head["visible"] < rem else rem
                head["visible"] -= take
                opp_qty_map[best_p] = max(0, opp_qty_map.get(best_p, 0) - take)
                rem -= take
                self._record_trade(order_id, side, head, take)
                if head["visible"] == 0:
                    if head["hidden"] > 0:
                        # 缺陷 1 修复：可见片被吃尽后必须出队，并按新展示片重新排到
                        # 同价格档位队列末尾（队尾 FIFO），不得继续霸占队头插队。
                        replenish = min(head["hidden"], head["peak"])
                        head["hidden"] -= replenish
                        head["visible"] = replenish
                        opp_qty_map[best_p] = opp_qty_map.get(best_p, 0) + replenish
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

    def process(self, events: list) -> dict:
        for ev in events or []:
            if not isinstance(ev, dict):
                continue
            etype = ev.get("type")
            if etype == "CANCEL":
                oid = ev.get("order_id", "")
                ord_obj = self.orders.get(oid)
                if ord_obj and ord_obj["active"]:
                    self._cancel_resting(ord_obj, deduct_depth=True)
            elif etype in ("LIMIT", "ICEBERG"):
                oid = ev.get("order_id")
                if not oid or oid in self.orders:
                    continue
                try:
                    qty = int(ev.get("qty", 0))
                    price = int(ev["price"])
                except (KeyError, TypeError, ValueError):
                    continue
                if qty <= 0:
                    continue
                peak = None
                if etype == "ICEBERG":
                    try:
                        peak = int(ev["peak"])
                    except (KeyError, TypeError, ValueError):
                        peak = None
                side = ev.get("side")
                if side not in ("BUY", "SELL"):
                    continue
                self._match_incoming(oid, ev.get("trader", ""), side, price, qty, peak)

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


def route_order_matching(events: list) -> dict:
    return _OrderBookEngine().process(events)
