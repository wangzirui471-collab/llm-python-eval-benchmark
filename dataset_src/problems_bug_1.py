# -*- coding: utf-8 -*-
"""遗留高耦合“屎山代码”静默缺陷修复前 5 题（BUG_01 ~ BUG_05）。"""

PROBLEMS_BUG_1 = []


def add(**kw):
    kw.setdefault("category", "BugFix")
    PROBLEMS_BUG_1.append(kw)


# ============================================================================
# BUG_01 (Hard): 多币种分账账本静默舍入漂移
# ============================================================================
add(
    id="BUG_01",
    difficulty="Hard",
    title="多币种分账账本静默舍入",
    entry_point="settle_billing_ledger",
    prompt=r'''请修复遗留多币种分账清算代码中的隐蔽静默缺陷（代码运行不报错，但分账金额与退款佣金冲销存在漂移误差）。函数签名：

def settle_billing_ledger(events: list[dict], config: dict) -> dict:

业务规约与修复要求：
1. 输入事件 events（按时间顺序给出），每条事件包含：
   - "event_id": str
   - "type": "CHARGE" | "REFUND" | "ADJUST"
   - "order_id": str
   - "currency": str（如 "USD"、"CNY"）
   - "amount": str | int | float（原币种金额，非负；"ADJUST" 时可正可负，表示直接向指定账户增减已结算分账，字段 "account": str）
   - 仅 "CHARGE" 提供 "splits": list[tuple[str, int]]，表示各分账方及万分比权重（bps 之和严格等于 10000，例如 [("merchant", 8500), ("partner", 1500)]）。
   - 仅 "REFUND" 提供 "parent_id": str（指向已发生的 "CHARGE" 事件）。
2. 配置 config 包含：
   - "rates": dict[str, str]，各币种对基准币种 CNY 的精确汇率字符串；
   - "fee_tiers": list[tuple[int, int]]，按基准币种分（cents）升序排列的阶梯门槛与抽佣万分比 (min_cents, fee_bps)，选取满足 gross_cents >= min_cents 的最大阈值对应费率；
   - "platform_account": str（默认 "_platform"）。
3. 精确分账与无损分摊（修复缺陷 1）：
   - 先使用十进制高精度（Decimal，ROUND_HALF_UP）将原币种金额乘以汇率换算为基准币种整数“分”（cents）。禁止用二进制 float 做累乘与分摊！
   - 算得 CHARGE 订单毛额 gross_cents 与阶梯平台佣金 fee_cents = (gross_cents * fee_bps + 5000) // 10000（四舍五入），可分账净额 net_cents = gross_cents - fee_cents。
   - 按 splits 权重将 net_cents 分配至各分账方时，必须采用“最大余数法（Hamilton 方法）”：先按 floor(net_cents * w / 10000) 分配基准分，剩余尾差按 (net_cents * w) % 10000 从大到小（余数相同按 splits 中出现靠前者优先）逐一 +1 分，保证各分账方实得之和严格等于 net_cents！
4. 退款冲销精确闭环（修复缺陷 2）：
   - 收到针对某笔 CHARGE 的 REFUND 时，按其自身汇率换算得本次退款毛额 ref_gross_cents（不得超过原单剩余未退毛额，超额部分截断至剩余未退毛额）。
   - 不得把部分退款当作一笔独立小单重走较低档阶梯佣金！若本次退完后该订单剩余未退毛额归零（即全额退尽），平台退回佣金 ref_fee_cents 等于原单剩余未退佣金（确保全额退款后订单净扣佣金与各方净得严格归零）；否则按原单成交时的实际 fee_cents 与 gross_cents 比例四舍五入计算本次应退佣金，并同样用最大余数法冲减各分账方余额。
5. 返回汇总字典：
   {"accounts": dict[str, int], "platform_fee": int, "total_gross": int, "total_refunded": int, "order_states": dict[str, dict]}
   其中 order_states[order_id] 含 {"gross": int, "refunded": int, "fee_charged": int, "fee_refunded": int}，所有金额单位均为基准币种整数分。保留 ADJUST 调账及未匹配/无效事件的既有历史兼容逻辑。

示例：
events = [{"event_id":"E1","type":"CHARGE","order_id":"O1","currency":"USD","amount":"10.00","splits":[("m",7000),("p",3000)]}]
config = {"rates":{"USD":"7.00"},"fee_tiers":[(0,100)],"platform_account":"_plat"}
-> gross=7000分, fee=70分, net=6930分 -> m=4851, p=2079, platform_fee=70。''',
    buggy_code=r'''from decimal import Decimal


class _LegacyBatchContext:
    def __init__(self, config: dict):
        self.rates = dict(config.get("rates", {}))
        self.fee_tiers = sorted(config.get("fee_tiers", [(0, 0)]), key=lambda x: x[0])
        self.platform_account = config.get("platform_account", "_platform")
        self.accounts: dict[str, float] = {}
        self.charges: dict[str, dict] = {}
        self.orders: dict[str, dict] = {}
        self.seen_events: set[str] = set()
        self.total_gross = 0.0
        self.total_refunded = 0.0
        self.platform_fee = 0.0

    def _credit(self, account: str, delta: float) -> None:
        prev = self.accounts.get(account, 0.0)
        self.accounts[account] = prev + delta

    def _pick_tier_bps(self, gross_cents: float) -> int:
        chosen = self.fee_tiers[0][1] if self.fee_tiers else 0
        for threshold, bps in self.fee_tiers:
            if gross_cents >= threshold:
                chosen = bps
            else:
                break
        return chosen

    def _convert_to_cents(self, currency: str, amount) -> float:
        rate_raw = self.rates.get(currency, "1.0")
        rate = float(rate_raw)
        val = float(amount)
        return round(val * rate * 100.0, 4)

    def _split_amount(self, net_cents: float, splits: list[tuple[str, int]]) -> list[tuple[str, float]]:
        allocated = []
        for acc, bps in splits:
            share = round(net_cents * (bps / 10000.0))
            allocated.append((acc, float(share)))
        return allocated

    def _ensure_order(self, order_id: str) -> dict:
        if order_id not in self.orders:
            self.orders[order_id] = {
                "gross": 0.0,
                "refunded": 0.0,
                "fee_charged": 0.0,
                "fee_refunded": 0.0,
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
        fee = float(round(gross * (bps / 10000.0)))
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
        bps = self._pick_tier_bps(eff_gross)
        ref_fee = float(round(eff_gross * (bps / 10000.0)))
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
        self._credit(acc, float(round(delta)))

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
            k: int(round(v))
            for k, v in self.accounts.items()
            if k != self.platform_account
        }
        clean_orders = {}
        for oid, st in self.orders.items():
            clean_orders[oid] = {
                "gross": int(round(st["gross"])),
                "refunded": int(round(st["refunded"])),
                "fee_charged": int(round(st["fee_charged"])),
                "fee_refunded": int(round(st["fee_refunded"])),
            }
        return {
            "accounts": clean_accounts,
            "platform_fee": int(round(self.platform_fee)),
            "total_gross": int(round(self.total_gross)),
            "total_refunded": int(round(self.total_refunded)),
            "order_states": clean_orders,
        }


def settle_billing_ledger(events: list[dict], config: dict) -> dict:
    ctx = _LegacyBatchContext(config)
    ctx.process(events)
    return ctx.build_report()
''',
    reference_solution=r'''from decimal import Decimal, ROUND_HALF_UP


class _ExactLedgerContext:
    def __init__(self, config: dict):
        self.rates: dict[str, Decimal] = {
            k: Decimal(str(v)) for k, v in config.get("rates", {}).items()
        }
        self.fee_tiers = sorted(config.get("fee_tiers", [(0, 0)]), key=lambda x: x[0])
        self.platform_account = config.get("platform_account", "_platform")
        self.accounts: dict[str, int] = {}
        self.charges: dict[str, dict] = {}
        self.orders: dict[str, dict[str, int]] = {}
        self.seen_events: set[str] = set()
        self.total_gross = 0
        self.total_refunded = 0
        self.platform_fee = 0

    def _credit(self, account: str, delta: int) -> None:
        self.accounts[account] = self.accounts.get(account, 0) + delta

    def _pick_tier_bps(self, gross_cents: int) -> int:
        chosen = self.fee_tiers[0][1] if self.fee_tiers else 0
        for threshold, bps in self.fee_tiers:
            if gross_cents >= threshold:
                chosen = bps
            else:
                break
        return chosen

    def _convert_to_cents(self, currency: str, amount) -> int:
        rate = self.rates.get(currency, Decimal("1"))
        val = amount if isinstance(amount, Decimal) else Decimal(str(amount))
        cents = (val * rate * Decimal("100")).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
        return int(cents)

    @staticmethod
    def _hamilton_split(amount_cents: int, splits: list[tuple[str, int]]) -> list[tuple[str, int]]:
        if amount_cents == 0 or not splits:
            return [(acc, 0) for acc, _ in splits]
        sign = -1 if amount_cents < 0 else 1
        total = abs(amount_cents)
        bases: list[int] = []
        rems: list[tuple[int, int]] = []
        used = 0
        for idx, (_, bps) in enumerate(splits):
            num = total * bps
            base, rem = divmod(num, 10000)
            bases.append(base)
            rems.append((-rem, idx))
            used += base
        leftover = total - used
        if leftover > 0:
            rems.sort()
            for k in range(leftover):
                bases[rems[k][1]] += 1
        return [(splits[i][0], sign * bases[i]) for i in range(len(splits))]

    def _ensure_order(self, order_id: str) -> dict[str, int]:
        st = self.orders.get(order_id)
        if st is None:
            st = {"gross": 0, "refunded": 0, "fee_charged": 0, "fee_refunded": 0}
            self.orders[order_id] = st
        return st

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
        parts = self._hamilton_split(net, splits)
        for acc, part in parts:
            self._credit(acc, part)
        self.platform_fee += fee
        self.total_gross += gross
        st = self._ensure_order(oid)
        st["gross"] += gross
        st["fee_charged"] += fee
        self.charges[eid] = {
            "order_id": oid,
            "gross": gross,
            "remaining_gross": gross,
            "fee": fee,
            "remaining_fee": fee,
            "remaining_net": net,
            "splits": list(splits),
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
            ref_net = charge["remaining_net"]
        else:
            orig_gross = charge["gross"]
            ref_fee = (eff_gross * charge["fee"] + orig_gross // 2) // orig_gross
            if ref_fee > charge["remaining_fee"]:
                ref_fee = charge["remaining_fee"]
            ref_net = eff_gross - ref_fee
            if ref_net > charge["remaining_net"]:
                ref_net = charge["remaining_net"]

        parts = self._hamilton_split(ref_net, charge["splits"])
        for acc, part in parts:
            self._credit(acc, -part)
        charge["remaining_gross"] -= eff_gross
        charge["remaining_fee"] -= ref_fee
        charge["remaining_net"] -= ref_net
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
            k: v for k, v in self.accounts.items() if k != self.platform_account
        }
        return {
            "accounts": clean_accounts,
            "platform_fee": self.platform_fee,
            "total_gross": self.total_gross,
            "total_refunded": self.total_refunded,
            "order_states": self.orders,
        }


def settle_billing_ledger(events: list[dict], config: dict) -> dict:
    ctx = _ExactLedgerContext(config)
    ctx.process(events)
    return ctx.build_report()
''',
    test_code=r'''def run_basic_tests(func):
    cfg = {"rates": {"USD": "7.00", "CNY": "1.00"}, "fee_tiers": [(0, 100), (10000, 200)], "platform_account": "_p"}
    evs = [
        {"event_id": "E1", "type": "CHARGE", "order_id": "O1", "currency": "USD", "amount": "10.00",
         "splits": [("m", 7000), ("p", 3000)]},
        {"event_id": "E1", "type": "CHARGE", "order_id": "O1", "currency": "USD", "amount": "10.00",
         "splits": [("m", 7000), ("p", 3000)]},  # 重复幂等忽略
        {"event_id": "E2", "type": "ADJUST", "order_id": "O1", "currency": "CNY", "amount": "-0.50", "account": "m"},
    ]
    res = func(evs, cfg)
    assert res["total_gross"] == 7000
    assert res["platform_fee"] == 70
    assert res["accounts"] == {"m": 4801, "p": 2079}
    assert res["order_states"]["O1"] == {"gross": 7000, "refunded": 0, "fee_charged": 70, "fee_refunded": 0}


def run_edge_tests(func):
    # 1. 最大余数法：net=101 分按 3333 / 3333 / 3334 分摊，各得之和必须严格等于 101（无尾差丢失）
    cfg1 = {"rates": {"CNY": "1.00"}, "fee_tiers": [(0, 0)]}
    r1 = func([{"event_id": "C1", "type": "CHARGE", "order_id": "O1", "currency": "CNY", "amount": "1.01",
                "splits": [("a", 3333), ("b", 3333), ("c", 3334)]}], cfg1)
    assert sum(r1["accounts"].values()) == 101
    assert r1["accounts"] == {"a": 34, "b": 33, "c": 34}

    # 2. 高阶梯订单拆分多次部分退款至全额：必须按原单佣金率冲回，全部退尽后净得和平台佣金严格归零
    cfg2 = {"rates": {"CNY": "1.00"}, "fee_tiers": [(0, 100), (10000, 500)]}
    evs2 = [
        {"event_id": "C2", "type": "CHARGE", "order_id": "O2", "currency": "CNY", "amount": "200.00",
         "splits": [("m", 6000), ("s", 4000)]},  # gross=20000, fee=1000(5%), net=19000
        {"event_id": "R1", "type": "REFUND", "order_id": "O2", "parent_id": "C2", "currency": "CNY", "amount": "60.00"},
        {"event_id": "R2", "type": "REFUND", "order_id": "O2", "parent_id": "C2", "currency": "CNY", "amount": "140.00"},
    ]
    r2 = func(evs2, cfg2)
    assert r2["platform_fee"] == 0
    assert r2["accounts"] == {"m": 0, "s": 0}
    assert r2["order_states"]["O2"]["fee_refunded"] == 1000

    # 3. 浮点乘法陷阱（0.29 * 100 在 IEEE754 float 下易漂移）
    cfg3 = {"rates": {"USD": "1.005"}, "fee_tiers": [(0, 0)]}
    r3 = func([{"event_id": "C3", "type": "CHARGE", "order_id": "O3", "currency": "USD", "amount": "10.00",
                "splits": [("a", 5000), ("b", 5000)]}], cfg3)
    assert r3["total_gross"] == 1005 and sum(r3["accounts"].values()) == 1005


def run_perf_test(func):
    import time
    import tracemalloc

    cfg = {"rates": {"USD": "7.1234", "CNY": "1.00"}, "fee_tiers": [(0, 100), (10000, 300), (100000, 500)]}
    events = []
    for i in range(12000):
        cid = f"C_{i}"
        oid = f"O_{i}"
        events.append({"event_id": cid, "type": "CHARGE", "order_id": oid, "currency": "USD",
                       "amount": "19.99", "splits": [("m1", 3333), ("m2", 3333), ("m3", 3334)]})
        if i % 3 == 0:
            events.append({"event_id": f"R_{i}", "type": "REFUND", "order_id": oid, "parent_id": cid,
                           "currency": "USD", "amount": "5.00"})

    t0 = time.perf_counter()
    res = func(events, cfg)
    dt = time.perf_counter() - t0
    assert res["total_gross"] > 0
    assert dt < 0.75, f"耗时过长: {dt:.3f}s"

    evs_m = events[:3000]
    tracemalloc.start()
    try:
        res2 = func(evs_m, cfg)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert res2["total_gross"] > 0
    assert peak < 28 * 1024 * 1024, f"峰值内存超标: {peak / (1024 * 1024):.1f}MB"
''',
)


# ============================================================================
# BUG_02 (Hard): 批次库存先到期先出静默污染
# ============================================================================
add(
    id="BUG_02",
    difficulty="Hard",
    title="批次库存先到期先出静默污染",
    entry_point="reconcile_inventory_batches",
    prompt=r'''请修复遗留仓储批次库存核销与跨仓调拨代码中的隐蔽静默缺陷（代码不抛错，但存在属性交叉污染与漏发缺货假象）。函数签名：

def reconcile_inventory_batches(
    initial_batches: list[dict],
    operations: list[dict],
) -> dict:

业务规约与修复要求：
1. 初始批次 initial_batches 中每条记录包含：
   - "batch_id": str, "warehouse": str, "sku": str, "expiry": str (YYYY-MM-DD),
   - "qty": int (现有物理总量), "reserved": int (已锁定预占量，可选默认 0),
   - "attrs": dict (如 {"zone": "cold", "tags": ["a"], "quarantine": False}，可含多层可变嵌套字段)。
   注意：函数不得修改调用方传入的 initial_batches 与 operations 内部任何字典或列表。
2. 操作序列 operations 按序执行，支持：
   - "INBOUND": 新增或合并进指定仓/SKU 批次（含 batch_id, warehouse, sku, expiry, qty, attrs）；若同一仓内 batch_id 已存在则直接叠加 qty（不丢失既有保留量）。
   - "RESERVE": 对指定 (warehouse, sku, qty, req_id) 按 FEFO 规则锁定库存：
     先剔除已隔离（attrs.get("quarantine") 为 True）及可用量 available <= 0 的批次，然后按 (expiry 升序, batch_id 字典序升序) 依次锁定，直到凑满 qty 或无可用批次为止。记录每笔预占的批次分配列表；若不足则尽可能部分预占（shortage = qty - allocated）。
   - "RELEASE": 释放指定 req_id 的全部或剩余预占，将对应批次的 reserved 扣回（保持原有批次不丢失）。
   - "SHIP": 核销已成功预占的 req_id（或若指定 immediate=True 且无 req_id 时直接按 FEFO 扣减可用物理库存），同步扣减物理 qty 与 reserved。
   - "TRANSFER": 将某仓某 batch_id 的指定数量 transfer_qty 调拨至目标仓 to_warehouse（并可选传入 new_batch_id、attr_updates 字典用于更新新仓该批次的 attrs 字段及可选 "add_tags": list[str] 列表，且仅能从当前可用量 available 中调拨，不得动用已被 RESERVE 锁定的数量）。
3. 缺陷修复重点：
   - 缺陷 1（深拷贝隔离）：在初始化克隆与 TRANSFER 拆分生成目标仓新批次时，必须对嵌套 attrs 做深拷贝隔离，随后在目标仓执行 attr_updates 或 add_tags 时绝对不能污染原仓剩余批次及原始输入中的 attrs！
   - 缺陷 2（零可用量幽灵批次）：当同仓库同 SKU 存在可用量为 0（已全被预占或物理量为 0）且效期更早的批次时，FEFO 遍历必须跳过它并继续检查后续效期更晚的可用批次，绝不可提前中断（break）导致明明有货却误报缺货！
4. 返回字典：
   {"batches": dict[tuple[str, str], dict], "reservations": dict[str, dict], "shortages": list[dict], "total_shipped": int}
   其中 batches 键为 (warehouse, batch_id)，每条保留 {"warehouse", "sku", "expiry", "qty", "reserved", "attrs"}；reservations 记录每个 req_id 的 {"status", "requested", "allocated", "allocations": dict[str, int]}。

示例：
batches = [{"batch_id":"B1","warehouse":"W1","sku":"S1","expiry":"2026-01-01","qty":5,"reserved":5,"attrs":{"tags":["x"]}},
           {"batch_id":"B2","warehouse":"W1","sku":"S1","expiry":"2026-02-01","qty":10,"reserved":0,"attrs":{"tags":["x"]}}]
ops = [{"op":"RESERVE","req_id":"R1","warehouse":"W1","sku":"S1","qty":4}]
-> R1 应跳过 B1，成功从 B2 预占 4，shortages 为空。''',
    buggy_code=r'''class _InventoryEngine:
    def __init__(self, initial_batches: list[dict]):
        self.batches: dict[tuple[str, str], dict] = {}
        self.reservations: dict[str, dict] = {}
        self.shortages: list[dict] = []
        self.total_shipped = 0
        for b in initial_batches:
            key = (b["warehouse"], b["batch_id"])
            copied = dict(b)
            copied.setdefault("reserved", 0)
            copied["attrs"] = dict(b.get("attrs", {}))
            self.batches[key] = copied

    def _available(self, rec: dict) -> int:
        return rec["qty"] - rec["reserved"]

    def _collect_candidates(self, warehouse: str, sku: str) -> list[tuple[tuple[str, str], dict]]:
        matched = []
        for key, rec in self.batches.items():
            if rec["warehouse"] == warehouse and rec["sku"] == sku:
                attrs = rec.get("attrs", {})
                if not attrs.get("quarantine", False):
                    matched.append((key, rec))
        matched.sort(key=lambda item: (item[1]["expiry"], item[0][1]))
        return matched

    def _handle_inbound(self, op: dict) -> None:
        wh = op["warehouse"]
        bid = op["batch_id"]
        key = (wh, bid)
        qty = int(op.get("qty", 0))
        if qty <= 0:
            return
        if key in self.batches:
            self.batches[key]["qty"] += qty
            return
        self.batches[key] = {
            "batch_id": bid,
            "warehouse": wh,
            "sku": op["sku"],
            "expiry": op["expiry"],
            "qty": qty,
            "reserved": 0,
            "attrs": dict(op.get("attrs", {})),
        }

    def _handle_reserve(self, op: dict) -> None:
        req_id = op["req_id"]
        wh = op["warehouse"]
        sku = op["sku"]
        need = int(op.get("qty", 0))
        if need <= 0 or req_id in self.reservations:
            return
        candidates = self._collect_candidates(wh, sku)
        rem = need
        allocs: dict[str, int] = {}
        for (_, bid), rec in candidates:
            avail = self._available(rec)
            if avail <= 0:
                break
            take = avail if avail < rem else rem
            rec["reserved"] += take
            allocs[bid] = allocs.get(bid, 0) + take
            rem -= take
            if rem == 0:
                break
        allocated = need - rem
        status = "RESERVED" if rem == 0 else ("PARTIAL" if allocated > 0 else "FAILED")
        self.reservations[req_id] = {
            "warehouse": wh,
            "sku": sku,
            "status": status,
            "requested": need,
            "allocated": allocated,
            "allocations": allocs,
        }
        if rem > 0:
            self.shortages.append({
                "req_id": req_id,
                "warehouse": wh,
                "sku": sku,
                "shortage": rem,
            })

    def _handle_release(self, op: dict) -> None:
        req_id = op["req_id"]
        res = self.reservations.get(req_id)
        if res is None or res["status"] in ("SHIPPED", "RELEASED"):
            return
        wh = res["warehouse"]
        for bid, cnt in res["allocations"].items():
            rec = self.batches.get((wh, bid))
            if rec is not None:
                rec["reserved"] = max(0, rec["reserved"] - cnt)
        res["status"] = "RELEASED"

    def _handle_ship(self, op: dict) -> None:
        req_id = op.get("req_id")
        if req_id and req_id in self.reservations:
            res = self.reservations[req_id]
            if res["status"] in ("SHIPPED", "RELEASED"):
                return
            wh = res["warehouse"]
            shipped_here = 0
            for bid, cnt in res["allocations"].items():
                rec = self.batches.get((wh, bid))
                if rec is not None:
                    actual = min(cnt, rec["qty"])
                    rec["qty"] -= actual
                    rec["reserved"] = max(0, rec["reserved"] - actual)
                    shipped_here += actual
            res["status"] = "SHIPPED"
            self.total_shipped += shipped_here
            return
        if op.get("immediate", False):
            wh = op["warehouse"]
            sku = op["sku"]
            need = int(op.get("qty", 0))
            if need <= 0:
                return
            rem = need
            for (_, _), rec in self._collect_candidates(wh, sku):
                avail = self._available(rec)
                if avail <= 0:
                    break
                take = avail if avail < rem else rem
                rec["qty"] -= take
                rem -= take
                self.total_shipped += take
                if rem == 0:
                    break

    def _handle_transfer(self, op: dict) -> None:
        from_wh = op["from_warehouse"]
        to_wh = op["to_warehouse"]
        src_bid = op["batch_id"]
        dst_bid = op.get("new_batch_id", src_bid)
        tqty = int(op.get("qty", 0))
        src_key = (from_wh, src_bid)
        src = self.batches.get(src_key)
        if src is None or tqty <= 0:
            return
        avail = self._available(src)
        if avail <= 0:
            return
        move_qty = min(avail, tqty)
        src["qty"] -= move_qty
        dst_key = (to_wh, dst_bid)
        if dst_key in self.batches:
            dst = self.batches[dst_key]
            dst["qty"] += move_qty
        else:
            dst = {
                "batch_id": dst_bid,
                "warehouse": to_wh,
                "sku": src["sku"],
                "expiry": src["expiry"],
                "qty": move_qty,
                "reserved": 0,
                "attrs": dict(src["attrs"]),
            }
            self.batches[dst_key] = dst
        updates = op.get("attr_updates")
        if updates:
            dst["attrs"].update(updates)
        add_tags = op.get("add_tags")
        if add_tags:
            tags = dst["attrs"].setdefault("tags", [])
            tags.extend(add_tags)

    def run(self, operations: list[dict]) -> dict:
        for op in operations:
            kind = op.get("op")
            if kind == "INBOUND":
                self._handle_inbound(op)
            elif kind == "RESERVE":
                self._handle_reserve(op)
            elif kind == "RELEASE":
                self._handle_release(op)
            elif kind == "SHIP":
                self._handle_ship(op)
            elif kind == "TRANSFER":
                self._handle_transfer(op)
        clean_batches = {}
        for key, rec in self.batches.items():
            clean_batches[key] = {
                "warehouse": rec["warehouse"],
                "sku": rec["sku"],
                "expiry": rec["expiry"],
                "qty": rec["qty"],
                "reserved": rec["reserved"],
                "attrs": rec["attrs"],
            }
        clean_res = {}
        for rid, res in self.reservations.items():
            clean_res[rid] = {
                "status": res["status"],
                "requested": res["requested"],
                "allocated": res["allocated"],
                "allocations": dict(res["allocations"]),
            }
        return {
            "batches": clean_batches,
            "reservations": clean_res,
            "shortages": list(self.shortages),
            "total_shipped": self.total_shipped,
        }


def reconcile_inventory_batches(
    initial_batches: list[dict],
    operations: list[dict],
) -> dict:
    engine = _InventoryEngine(initial_batches)
    return engine.run(operations)
''',
    reference_solution=r'''import copy


class _ExactInventoryEngine:
    def __init__(self, initial_batches: list[dict]):
        self.batches: dict[tuple[str, str], dict] = {}
        self.reservations: dict[str, dict] = {}
        self.shortages: list[dict] = []
        self.total_shipped = 0
        for b in initial_batches:
            key = (b["warehouse"], b["batch_id"])
            copied = copy.deepcopy(b)
            copied.setdefault("reserved", 0)
            copied.setdefault("attrs", {})
            self.batches[key] = copied

    @staticmethod
    def _available(rec: dict) -> int:
        return rec["qty"] - rec["reserved"]

    def _collect_candidates(self, warehouse: str, sku: str) -> list[tuple[tuple[str, str], dict]]:
        matched = []
        for key, rec in self.batches.items():
            if rec["warehouse"] == warehouse and rec["sku"] == sku:
                if rec["qty"] - rec["reserved"] <= 0:
                    continue
                attrs = rec.get("attrs", {})
                if not attrs.get("quarantine", False):
                    matched.append((key, rec))
        matched.sort(key=lambda item: (item[1]["expiry"], item[0][1]))
        return matched

    def _handle_inbound(self, op: dict) -> None:
        wh = op["warehouse"]
        bid = op["batch_id"]
        key = (wh, bid)
        qty = int(op.get("qty", 0))
        if qty <= 0:
            return
        if key in self.batches:
            self.batches[key]["qty"] += qty
            return
        self.batches[key] = {
            "batch_id": bid,
            "warehouse": wh,
            "sku": op["sku"],
            "expiry": op["expiry"],
            "qty": qty,
            "reserved": 0,
            "attrs": copy.deepcopy(op.get("attrs", {})),
        }

    def _handle_reserve(self, op: dict) -> None:
        req_id = op["req_id"]
        wh = op["warehouse"]
        sku = op["sku"]
        need = int(op.get("qty", 0))
        if need <= 0 or req_id in self.reservations:
            return
        candidates = self._collect_candidates(wh, sku)
        rem = need
        allocs: dict[str, int] = {}
        for (_, bid), rec in candidates:
            avail = self._available(rec)
            if avail <= 0:
                continue
            take = avail if avail < rem else rem
            rec["reserved"] += take
            allocs[bid] = allocs.get(bid, 0) + take
            rem -= take
            if rem == 0:
                break
        allocated = need - rem
        status = "RESERVED" if rem == 0 else ("PARTIAL" if allocated > 0 else "FAILED")
        self.reservations[req_id] = {
            "warehouse": wh,
            "sku": sku,
            "status": status,
            "requested": need,
            "allocated": allocated,
            "allocations": allocs,
        }
        if rem > 0:
            self.shortages.append({
                "req_id": req_id,
                "warehouse": wh,
                "sku": sku,
                "shortage": rem,
            })

    def _handle_release(self, op: dict) -> None:
        req_id = op["req_id"]
        res = self.reservations.get(req_id)
        if res is None or res["status"] in ("SHIPPED", "RELEASED"):
            return
        wh = res["warehouse"]
        for bid, cnt in res["allocations"].items():
            rec = self.batches.get((wh, bid))
            if rec is not None:
                rec["reserved"] = max(0, rec["reserved"] - cnt)
        res["status"] = "RELEASED"

    def _handle_ship(self, op: dict) -> None:
        req_id = op.get("req_id")
        if req_id and req_id in self.reservations:
            res = self.reservations[req_id]
            if res["status"] in ("SHIPPED", "RELEASED"):
                return
            wh = res["warehouse"]
            shipped_here = 0
            for bid, cnt in res["allocations"].items():
                rec = self.batches.get((wh, bid))
                if rec is not None:
                    actual = min(cnt, rec["qty"])
                    rec["qty"] -= actual
                    rec["reserved"] = max(0, rec["reserved"] - actual)
                    shipped_here += actual
            res["status"] = "SHIPPED"
            self.total_shipped += shipped_here
            return
        if op.get("immediate", False):
            wh = op["warehouse"]
            sku = op["sku"]
            need = int(op.get("qty", 0))
            if need <= 0:
                return
            rem = need
            for (_, _), rec in self._collect_candidates(wh, sku):
                avail = self._available(rec)
                if avail <= 0:
                    continue
                take = avail if avail < rem else rem
                rec["qty"] -= take
                rem -= take
                self.total_shipped += take
                if rem == 0:
                    break

    def _handle_transfer(self, op: dict) -> None:
        from_wh = op["from_warehouse"]
        to_wh = op["to_warehouse"]
        src_bid = op["batch_id"]
        dst_bid = op.get("new_batch_id", src_bid)
        tqty = int(op.get("qty", 0))
        src_key = (from_wh, src_bid)
        src = self.batches.get(src_key)
        if src is None or tqty <= 0:
            return
        avail = self._available(src)
        if avail <= 0:
            return
        move_qty = min(avail, tqty)
        src["qty"] -= move_qty
        dst_key = (to_wh, dst_bid)
        if dst_key in self.batches:
            dst = self.batches[dst_key]
            dst["qty"] += move_qty
        else:
            dst = {
                "batch_id": dst_bid,
                "warehouse": to_wh,
                "sku": src["sku"],
                "expiry": src["expiry"],
                "qty": move_qty,
                "reserved": 0,
                "attrs": copy.deepcopy(src["attrs"]),
            }
            self.batches[dst_key] = dst
        updates = op.get("attr_updates")
        if updates:
            dst["attrs"].update(copy.deepcopy(updates))
        add_tags = op.get("add_tags")
        if add_tags:
            tags = dst["attrs"].setdefault("tags", [])
            tags.extend(add_tags)

    def run(self, operations: list[dict]) -> dict:
        for op in operations:
            kind = op.get("op")
            if kind == "INBOUND":
                self._handle_inbound(op)
            elif kind == "RESERVE":
                self._handle_reserve(op)
            elif kind == "RELEASE":
                self._handle_release(op)
            elif kind == "SHIP":
                self._handle_ship(op)
            elif kind == "TRANSFER":
                self._handle_transfer(op)
        clean_batches = {}
        for key, rec in self.batches.items():
            clean_batches[key] = {
                "warehouse": rec["warehouse"],
                "sku": rec["sku"],
                "expiry": rec["expiry"],
                "qty": rec["qty"],
                "reserved": rec["reserved"],
                "attrs": rec["attrs"],
            }
        clean_res = {}
        for rid, res in self.reservations.items():
            clean_res[rid] = {
                "status": res["status"],
                "requested": res["requested"],
                "allocated": res["allocated"],
                "allocations": dict(res["allocations"]),
            }
        return {
            "batches": clean_batches,
            "reservations": clean_res,
            "shortages": list(self.shortages),
            "total_shipped": self.total_shipped,
        }


def reconcile_inventory_batches(
    initial_batches: list[dict],
    operations: list[dict],
) -> dict:
    engine = _ExactInventoryEngine(initial_batches)
    return engine.run(operations)
''',
    test_code=r'''def run_basic_tests(func):
    batches = [
        {"batch_id": "B2", "warehouse": "W1", "sku": "S1", "expiry": "2026-05-01", "qty": 10, "attrs": {"zone": "cold"}},
        {"batch_id": "B1", "warehouse": "W1", "sku": "S1", "expiry": "2026-03-01", "qty": 4, "attrs": {"zone": "cold"}},
    ]
    ops = [
        {"op": "RESERVE", "req_id": "R1", "warehouse": "W1", "sku": "S1", "qty": 6},
        {"op": "SHIP", "req_id": "R1"},
        {"op": "INBOUND", "batch_id": "B3", "warehouse": "W1", "sku": "S1", "expiry": "2026-06-01", "qty": 3, "attrs": {}},
    ]
    res = func(batches, ops)
    assert res["total_shipped"] == 6
    assert res["batches"][("W1", "B1")]["qty"] == 0
    assert res["batches"][("W1", "B2")]["qty"] == 8
    assert res["batches"][("W1", "B3")]["qty"] == 3


def run_edge_tests(func):
    # 1. 零可用量幽灵批次排在有效批次之前，不得触发提前 break 误报缺货
    batches1 = [
        {"batch_id": "A_ZERO", "warehouse": "W1", "sku": "S1", "expiry": "2026-01-01", "qty": 5, "reserved": 5, "attrs": {"tags": ["base"]}},
        {"batch_id": "B_OK", "warehouse": "W1", "sku": "S1", "expiry": "2026-02-01", "qty": 10, "reserved": 0, "attrs": {"tags": ["base"]}},
    ]
    r1 = func(batches1, [
        {"op": "RESERVE", "req_id": "REQ1", "warehouse": "W1", "sku": "S1", "qty": 6},
        {"op": "SHIP", "immediate": True, "warehouse": "W1", "sku": "S1", "qty": 4},
    ])
    assert r1["shortages"] == []
    assert r1["reservations"]["REQ1"]["status"] == "RESERVED"
    assert r1["batches"][("W1", "B_OK")]["qty"] == 6 and r1["total_shipped"] == 4

    # 2. TRANSFER 浅拷贝嵌套字典/列表污染检查
    orig_tags = ["cold"]
    batches2 = [
        {"batch_id": "B1", "warehouse": "W1", "sku": "S1", "expiry": "2026-03-01", "qty": 20, "attrs": {"tags": orig_tags, "meta": {"ok": True}}},
    ]
    r2 = func(batches2, [
        {"op": "TRANSFER", "from_warehouse": "W1", "to_warehouse": "W2", "batch_id": "B1",
         "new_batch_id": "B1_W2", "qty": 8, "add_tags": ["inspected"], "attr_updates": {"quarantine": True}},
    ])
    assert r2["batches"][("W1", "B1")]["attrs"]["tags"] == ["cold"]
    assert r2["batches"][("W2", "B1_W2")]["attrs"]["tags"] == ["cold", "inspected"]
    assert orig_tags == ["cold"] and batches2[0]["qty"] == 20


def run_perf_test(func):
    import time
    import tracemalloc

    batches = [
        {"batch_id": f"B_{i:04d}", "warehouse": "W1", "sku": f"S_{i % 20}",
         "expiry": f"2026-{(i % 12) + 1:02d}-01", "qty": 100, "reserved": (100 if i % 4 == 0 else 0),
         "attrs": {"tags": ["init"]}}
        for i in range(1500)
    ]
    ops = []
    for k in range(3000):
        ops.append({"op": "RESERVE", "req_id": f"R_{k}", "warehouse": "W1", "sku": f"S_{k % 20}", "qty": 3})
        if k % 5 == 0:
            ops.append({"op": "RELEASE", "req_id": f"R_{k}"})
        elif k % 5 == 1:
            ops.append({"op": "SHIP", "req_id": f"R_{k}"})

    t0 = time.perf_counter()
    res = func(batches, ops)
    dt = time.perf_counter() - t0
    assert res["total_shipped"] > 0
    assert dt < 0.75, f"耗时过长: {dt:.3f}s"

    tracemalloc.start()
    try:
        res2 = func(batches[:300], ops[:600])
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert res2["total_shipped"] >= 0
    assert peak < 28 * 1024 * 1024, f"峰值内存超标: {peak / (1024 * 1024):.1f}MB"
''',
)


# ============================================================================
# BUG_03 (Hard): 灰度规则引擎状态泄露与假值覆盖
# ============================================================================
add(
    id="BUG_03",
    difficulty="Hard",
    title="灰度规则引擎状态泄露与假值",
    entry_point="evaluate_feature_flags",
    prompt=r'''请修复遗留特性开关与灰度规则引擎中的隐蔽静默缺陷（代码不崩溃，但假值被吞且跨请求状态泄露）。函数签名：

def evaluate_feature_flags(
    flags_spec: dict[str, dict],
    requests: list[dict],
) -> list[dict]:

业务规约与修复要求：
1. flags_spec 定义每个开关名 flag_name 的配置字典：
   - "default": Any（兜底默认值，可为 False、0、""、None、list 等任意值）
   - "rollout": list[dict]，有序规则列表（按顺序匹配第一条命中的规则），每条规则含：
     - "conditions": list[tuple[str, str, Any]]（(字段名, 运算符, 目标值)，全部满足才命中；支持 "eq", "neq", "in", "gte", "lte", "contains"）
     - "percent": int（可选，0~10000 万分比，默认 10000；通过确定性哈希 hashlib.sha256(f"{flag_name}:{user_id}".encode()).digest() 前 4 字节无符号整数 % 10000 < percent 放行）
     - "value": Any（命中后返回的配置值，注意可为 False、0、""！）
     - "env": str（可选；若指定且与请求 env 不相等则跳过）
   - "user_overrides": dict[str, Any]，按 user_id 精确覆盖，优先级高于规则与默认值；注意值可为 False、0、""！
2. requests 中每个请求为 {"user_id": str, "env": str, "attrs": dict, "req_overrides": dict (可选，单次请求级强制覆盖，优先级最高)}。
3. 返回与 requests 等长的结果列表，每项为：
   {"user_id": str, "env": str, "values": dict[str, Any], "sources": dict[str, str]}
   其中 sources[flag] 为命中来源（"req_override" | "user_override" | "rule" | "default"）。
4. 缺陷修复重点：
   - 缺陷 1（可变默认缓存跨请求泄露）：遗留代码中条件评估器和覆盖合并器把缓存字典作为可变默认参数或未按 (env, user_id) 隔离，导致上一个请求的 req_overrides 或环境依赖规则污染下一个同 user_id（或不同请求）的评估结果！每个请求的评估必须完全独立。
   - 缺陷 2（假值吞没）：遗留代码采用 `or` 或布尔真值判断合并多层优先级（req_override -> user_override -> rule -> default），导致显式设置的 False、0、"" 被错误跳过并落回默认值！必须严格区分“键不存在 / None（视未配置，除非显式包含于覆盖字典中且允许显式配置 None）”与假值 False/0/""。
   （特别说明：若 req_overrides 中显式包含某 flag 键且值不为 None——或显式设置 False/0/""——必须生效；user_overrides 同理。）

示例：
spec = {"dark_mode": {"default": True, "user_overrides": {"u1": False}, "rollout": []}}
evaluate_feature_flags(spec, [{"user_id": "u1", "env": "prod", "attrs": {}}])
-> values["dark_mode"] 必须为 False，source 为 "user_override"。''',
    buggy_code=r'''import hashlib


class _RuleMatcher:
    def __init__(self):
        self._compiled_ops = {
            "eq": self._op_eq,
            "neq": self._op_neq,
            "in": self._op_in,
            "gte": self._op_gte,
            "lte": self._op_lte,
            "contains": self._op_contains,
        }

    @staticmethod
    def _op_eq(left, right) -> bool:
        return left == right

    @staticmethod
    def _op_neq(left, right) -> bool:
        return left != right

    @staticmethod
    def _op_in(left, right) -> bool:
        if right is None:
            return False
        return left in right

    @staticmethod
    def _op_gte(left, right) -> bool:
        if left is None or right is None:
            return False
        try:
            return left >= right
        except TypeError:
            return False

    @staticmethod
    def _op_lte(left, right) -> bool:
        if left is None or right is None:
            return False
        try:
            return left <= right
        except TypeError:
            return False

    @staticmethod
    def _op_contains(left, right) -> bool:
        if left is None or right is None:
            return False
        try:
            return right in left
        except TypeError:
            return False

    def match_all(self, conditions: list[tuple], attrs: dict) -> bool:
        for cond in conditions:
            if len(cond) != 3:
                return False
            field, op, target = cond
            fn = self._compiled_ops.get(op)
            if fn is None:
                return False
            if field not in attrs:
                return False
            if not fn(attrs[field], target):
                return False
        return True


def _bucket_score(flag_name: str, user_id: str) -> int:
    digest = hashlib.sha256(f"{flag_name}:{user_id}".encode("utf-8")).digest()
    raw = int.from_bytes(digest[:4], "big")
    return raw % 10000


def _resolve_single_flag(
    flag_name: str,
    spec: dict,
    req: dict,
    matcher: _RuleMatcher,
    memo: dict = {},
) -> tuple[object, str]:
    user_id = req.get("user_id", "")
    env = req.get("env", "prod")
    attrs = req.get("attrs", {})
    req_ov = req.get("req_overrides") or {}
    user_ov = spec.get("user_overrides") or {}

    cache_key = (flag_name, user_id)
    if not req_ov and cache_key in memo:
        return memo[cache_key]

    req_val = req_ov.get(flag_name)
    if req_val:
        return req_val, "req_override"

    usr_val = user_ov.get(user_id)
    rule_val = None
    for rule in spec.get("rollout", []):
        rule_env = rule.get("env")
        if rule_env is not None and rule_env != env:
            continue
        conds = rule.get("conditions") or []
        if not matcher.match_all(conds, attrs):
            continue
        pct = int(rule.get("percent", 10000))
        if pct < 10000 and _bucket_score(flag_name, user_id) >= pct:
            continue
        rule_val = rule.get("value")
        break

    default_val = spec.get("default")
    chosen = usr_val or rule_val or default_val
    if usr_val:
        source = "user_override"
    elif rule_val:
        source = "rule"
    else:
        source = "default"

    if not req_ov:
        memo[cache_key] = (chosen, source)
    return chosen, source


class _FlagEvaluator:
    def __init__(self, flags_spec: dict[str, dict]):
        self.flags_spec = flags_spec
        self.matcher = _RuleMatcher()

    def _compile_flag_index(self) -> dict[str, dict]:
        indexed: dict[str, dict] = {}
        for name, spec in self.flags_spec.items():
            rules = []
            for r in spec.get("rollout", []):
                rules.append({
                    "env": r.get("env"),
                    "conditions": list(r.get("conditions") or []),
                    "percent": int(r.get("percent", 10000)),
                    "value": r.get("value"),
                })
            indexed[name] = {
                "default": spec.get("default"),
                "user_overrides": dict(spec.get("user_overrides") or {}),
                "rollout": rules,
            }
        return indexed

    def _sanitize_request(self, req: dict) -> dict:
        raw_attrs = req.get("attrs") or {}
        clean_attrs = {}
        for k, v in raw_attrs.items():
            clean_attrs[str(k)] = v
        raw_ov = req.get("req_overrides") or {}
        clean_ov = {}
        for k, v in raw_ov.items():
            clean_ov[str(k)] = v
        return {
            "user_id": str(req.get("user_id", "")),
            "env": str(req.get("env", "prod")),
            "attrs": clean_attrs,
            "req_overrides": clean_ov,
        }

    def eval_one(self, raw_req: dict) -> dict:
        if not hasattr(self, "_compiled_index"):
            self._compiled_index = self._compile_flag_index()
        req = self._sanitize_request(raw_req)
        values = {}
        sources = {}
        for flag_name, spec in self._compiled_index.items():
            val, src = _resolve_single_flag(flag_name, spec, req, self.matcher)
            values[flag_name] = val
            sources[flag_name] = src
        return {
            "user_id": req["user_id"],
            "env": req["env"],
            "values": values,
            "sources": sources,
        }

    def eval_batch(self, requests: list[dict]) -> list[dict]:
        out = []
        source_hits: dict[str, int] = {}
        for raw_req in requests:
            res = self.eval_one(raw_req)
            for src in res["sources"].values():
                source_hits[src] = source_hits.get(src, 0) + 1
            out.append(res)
        self._last_summary = source_hits
        return out


def evaluate_feature_flags(
    flags_spec: dict[str, dict],
    requests: list[dict],
) -> list[dict]:
    evaluator = _FlagEvaluator(flags_spec)
    return evaluator.eval_batch(requests)
''',
    reference_solution=r'''import copy
import hashlib


class _ExactRuleMatcher:
    def __init__(self):
        self._compiled_ops = {
            "eq": lambda l, r: l == r,
            "neq": lambda l, r: l != r,
            "in": lambda l, r: (r is not None) and (l in r),
            "gte": self._op_gte,
            "lte": self._op_lte,
            "contains": self._op_contains,
        }

    @staticmethod
    def _op_gte(left, right) -> bool:
        if left is None or right is None:
            return False
        try:
            return left >= right
        except TypeError:
            return False

    @staticmethod
    def _op_lte(left, right) -> bool:
        if left is None or right is None:
            return False
        try:
            return left <= right
        except TypeError:
            return False

    @staticmethod
    def _op_contains(left, right) -> bool:
        if left is None or right is None:
            return False
        try:
            return right in left
        except TypeError:
            return False

    def match_all(self, conditions: list[tuple], attrs: dict) -> bool:
        for cond in conditions:
            if len(cond) != 3:
                return False
            field, op, target = cond
            fn = self._compiled_ops.get(op)
            if fn is None or field not in attrs:
                return False
            if not fn(attrs[field], target):
                return False
        return True


def _bucket_score(flag_name: str, user_id: str) -> int:
    digest = hashlib.sha256(f"{flag_name}:{user_id}".encode("utf-8")).digest()
    return int.from_bytes(digest[:4], "big") % 10000


class _ExactFlagEvaluator:
    def __init__(self, flags_spec: dict[str, dict]):
        self.flags_spec = flags_spec
        self.matcher = _ExactRuleMatcher()

    def _resolve_single_flag(self, flag_name: str, spec: dict, req: dict) -> tuple[object, str]:
        user_id = req["user_id"]
        env = req["env"]
        attrs = req["attrs"]
        req_ov = req["req_overrides"]
        user_ov = spec.get("user_overrides") or {}

        if flag_name in req_ov and req_ov[flag_name] is not None:
            return copy.deepcopy(req_ov[flag_name]), "req_override"

        if user_id in user_ov and user_ov[user_id] is not None:
            return copy.deepcopy(user_ov[user_id]), "user_override"

        for rule in spec.get("rollout", []):
            rule_env = rule.get("env")
            if rule_env is not None and rule_env != env:
                continue
            conds = rule.get("conditions") or []
            if not self.matcher.match_all(conds, attrs):
                continue
            pct = int(rule.get("percent", 10000))
            if pct < 10000 and _bucket_score(flag_name, user_id) >= pct:
                continue
            return copy.deepcopy(rule.get("value")), "rule"

        return copy.deepcopy(spec.get("default")), "default"

    def eval_batch(self, requests: list[dict]) -> list[dict]:
        out: list[dict] = []
        for raw_req in requests:
            req = {
                "user_id": str(raw_req.get("user_id", "")),
                "env": str(raw_req.get("env", "prod")),
                "attrs": raw_req.get("attrs") or {},
                "req_overrides": raw_req.get("req_overrides") or {},
            }
            values = {}
            sources = {}
            for flag_name, spec in self.flags_spec.items():
                val, src = self._resolve_single_flag(flag_name, spec, req)
                values[flag_name] = val
                sources[flag_name] = src
            out.append({
                "user_id": req["user_id"],
                "env": req["env"],
                "values": values,
                "sources": sources,
            })
        return out


def evaluate_feature_flags(
    flags_spec: dict[str, dict],
    requests: list[dict],
) -> list[dict]:
    return _ExactFlagEvaluator(flags_spec).eval_batch(requests)
''',
    test_code=r'''def run_basic_tests(func):
    spec = {
        "new_ui": {
            "default": False,
            "user_overrides": {"vip": True},
            "rollout": [
                {"env": "staging", "conditions": [("tier", "eq", "pro")], "value": True},
            ],
        },
        "quota": {
            "default": 100,
            "rollout": [{"conditions": [("age", "gte", 18)], "value": 500}],
        },
    }
    res = func(spec, [
        {"user_id": "vip", "env": "prod", "attrs": {}},
        {"user_id": "u2", "env": "staging", "attrs": {"tier": "pro", "age": 20}},
        {"user_id": "u3", "env": "prod", "attrs": {"age": 12}},
    ])
    assert res[0]["values"] == {"new_ui": True, "quota": 100} and res[0]["sources"]["new_ui"] == "user_override"
    assert res[1]["values"] == {"new_ui": True, "quota": 500}
    assert res[2]["values"] == {"new_ui": False, "quota": 100}


def run_edge_tests(func):
    # 1. 假值（False / 0 / ""）覆盖绝对不能被 or 吞掉！
    spec = {
        "enable_banner": {"default": True, "user_overrides": {"u1": False}, "rollout": [{"conditions": [], "value": True}]},
        "retry_limit": {"default": 5, "rollout": [{"conditions": [("low", "eq", True)], "value": 0}]},
        "prefix": {"default": "v1", "rollout": []},
    }
    res = func(spec, [
        {"user_id": "u1", "env": "prod", "attrs": {"low": True}, "req_overrides": {"prefix": ""}},
        {"user_id": "u2", "env": "prod", "attrs": {"low": False}, "req_overrides": {"enable_banner": False}},
    ])
    assert res[0]["values"] == {"enable_banner": False, "retry_limit": 0, "prefix": ""}
    assert res[0]["sources"] == {"enable_banner": "user_override", "retry_limit": "rule", "prefix": "req_override"}
    assert res[1]["values"]["enable_banner"] is False and res[1]["sources"]["enable_banner"] == "req_override"

    # 2. 跨环境、跨属性及多次调用绝对不能出现缓存状态泄露！
    spec2 = {
        "beta": {
            "default": "off",
            "rollout": [{"env": "staging", "conditions": [("role", "eq", "qa")], "value": "on"}],
        }
    }
    r_a = func(spec2, [
        {"user_id": "same_u", "env": "staging", "attrs": {"role": "qa"}},
        {"user_id": "same_u", "env": "prod", "attrs": {"role": "qa"}},
    ])
    r_b = func(spec2, [{"user_id": "same_u", "env": "prod", "attrs": {"role": "guest"}}])
    assert r_a[0]["values"]["beta"] == "on"
    assert r_a[1]["values"]["beta"] == "off"
    assert r_b[0]["values"]["beta"] == "off"


def run_perf_test(func):
    import time
    import tracemalloc

    spec = {
        f"flag_{i}": {
            "default": False,
            "user_overrides": {"u_special": True},
            "rollout": [
                {"env": "prod", "conditions": [("country", "in", ("CN", "US")), ("score", "gte", 50)], "percent": 5000, "value": True}
            ],
        }
        for i in range(15)
    }
    reqs = [
        {"user_id": f"u_{k}", "env": "prod", "attrs": {"country": "CN", "score": k % 100}}
        for k in range(2500)
    ]

    t0 = time.perf_counter()
    res = func(spec, reqs)
    dt = time.perf_counter() - t0
    assert len(res) == 2500
    assert dt < 0.75, f"耗时过长: {dt:.3f}s"

    tracemalloc.start()
    try:
        res2 = func(spec, reqs[:600])
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert len(res2) == 600
    assert peak < 24 * 1024 * 1024, f"峰值内存超标: {peak / (1024 * 1024):.1f}MB"
''',
)


# ============================================================================
# BUG_04 (Hard): 传感器时序清洗与分桶静默偏移
# ============================================================================
add(
    id="BUG_04",
    difficulty="Hard",
    title="传感器时序清洗与分桶偏移",
    entry_point="merge_sensor_timeseries",
    prompt=r'''请修复遗留物联网传感器时序清洗与分桶聚合代码中的隐蔽静默缺陷（代码正常返回，但连续异常毛刺会漏网、负时间戳分桶错位且长断档会错误插值）。函数签名：

def merge_sensor_timeseries(
    readings: list[tuple[int, float]],
    origin_ms: int,
    bucket_ms: int,
    outlier_delta: float,
    max_gap_buckets: int,
) -> list[dict]:

业务规约与修复要求：
1. 输入 readings 为 (timestamp_ms, value) 列表，可能乱序、存在相同时间戳重复读数、时间戳可能小于 origin_ms。
   当 bucket_ms <= 0 时抛出 ValueError；readings 为空时返回空列表 []。
2. 排序与同时间戳去重：
   先按 timestamp_ms 升序排序；对于完全相同的 timestamp_ms，合并为一个点，值为这些同时间戳读数的算术平均值。
3. 离群毛刺单向阶跃过滤（修复缺陷 1）：
   按时间从左到右扫描去重后的序列：保留首点作为当前有效基准值 last_valid；对后续每个点 (ts, val)，若 abs(val - last_valid) > outlier_delta，则视为离群尖峰直接剔除（不更新 last_valid）；否则保留该点并更新 last_valid = val。
   （遗留代码在遍历中直接原地 del 删除元素却继续递增下标，导致紧邻在被删离群点后面的第二个离群点被跳过漏删！）
4. 对齐分桶（修复缺陷 2a）：
   对清洗后的每个有效点 (ts, val)，其所属桶索引必须严格按数学向下取整计算：
   bucket_idx = (ts - origin_ms) // bucket_ms
   （即当 ts < origin_ms 时也必须向负无穷取整，如 origin=1000, bucket=100 时 ts=950 属桶 -1；禁止用 int((ts - origin_ms) / bucket_ms) 向零截断导致 0 号桶混入两侧跨零点！）。
   每个非空桶的输出时间戳为 origin_ms + bucket_idx * bucket_ms，聚合值 round(桶内均值, 4)，count 为该桶原始有效点数，interpolated 为 False。
5. 有限断档线性插值（修复缺陷 2b）：
   从最小非空桶 min_b 到最大非空桶 max_b 连续输出每个桶：
   - 若相邻两个非空桶 b_left 与 b_right 之间存在 gap = (b_right - b_left - 1) 个连续空桶：
     - 当 1 <= gap <= max_gap_buckets：使用两端非空桶的（未提前四舍五入或已算出的）均值 v_left、v_right 按线性比例插值：第 k 个空桶（k=1..gap）的值为 round(v_left + (v_right - v_left) * k / (gap + 1), 4)，count=0，interpolated=True；
     - 当 gap > max_gap_buckets：断档过长禁止造假插值，这些空桶必须输出 value=None，count=0，interpolated=False！
   返回按 bucket_start 升序排列的字典列表：
   [{"bucket_idx": int, "bucket_start": int, "value": float | None, "count": int, "interpolated": bool}, ...]。

示例：
merge_sensor_timeseries([(950, 10.0), (1050, 20.0)], 1000, 100, 50.0, 2)
-> 两个点分别落入桶 -1（900）和桶 0（1000），互不合并！''',
    buggy_code=r'''class _TimeseriesCleaner:
    def __init__(self, origin_ms: int, bucket_ms: int, outlier_delta: float, max_gap_buckets: int):
        if bucket_ms <= 0:
            raise ValueError("bucket_ms must be positive")
        self.origin_ms = origin_ms
        self.bucket_ms = bucket_ms
        self.outlier_delta = outlier_delta
        self.max_gap_buckets = max(0, max_gap_buckets)

    def _dedup_sorted(self, readings: list[tuple[int, float]]) -> list[tuple[int, float]]:
        ordered = sorted(readings, key=lambda x: x[0])
        merged: list[tuple[int, float]] = []
        cur_ts = ordered[0][0]
        acc = 0.0
        cnt = 0
        for ts, val in ordered:
            if ts == cur_ts:
                acc += float(val)
                cnt += 1
            else:
                merged.append((cur_ts, acc / cnt))
                cur_ts = ts
                acc = float(val)
                cnt = 1
        merged.append((cur_ts, acc / cnt))
        return merged

    def _filter_outliers(self, points: list[tuple[int, float]]) -> list[tuple[int, float]]:
        work = list(points)
        if len(work) <= 1:
            return work
        last_valid = work[0][1]
        idx = 1
        while idx < len(work):
            val = work[idx][1]
            if abs(val - last_valid) > self.outlier_delta:
                del work[idx]
                idx += 1
                continue
            last_valid = val
            idx += 1
        return work

    def _bucketize(self, points: list[tuple[int, float]]) -> dict[int, tuple[float, int]]:
        groups: dict[int, list[float]] = {}
        for ts, val in points:
            b_idx = int((ts - self.origin_ms) / self.bucket_ms)
            if b_idx not in groups:
                groups[b_idx] = [val, 1]
            else:
                groups[b_idx][0] += val
                groups[b_idx][1] += 1
        buckets: dict[int, tuple[float, int]] = {}
        for b_idx, (total_v, cnt) in groups.items():
            buckets[b_idx] = (total_v / cnt, cnt)
        return buckets

    def _build_gap_entries(self, left_idx: int, left_val: float, right_idx: int, right_val: float) -> list[dict]:
        gap = right_idx - left_idx - 1
        entries: list[dict] = []
        if gap <= 0:
            return entries
        step = (right_val - left_val) / (gap + 1)
        for k in range(1, gap + 1):
            b_idx = left_idx + k
            start_ts = self.origin_ms + b_idx * self.bucket_ms
            if k <= self.max_gap_buckets:
                val = round(left_val + step * k, 4)
                entries.append({
                    "bucket_idx": b_idx,
                    "bucket_start": start_ts,
                    "value": val,
                    "count": 0,
                    "interpolated": True,
                })
            else:
                entries.append({
                    "bucket_idx": b_idx,
                    "bucket_start": start_ts,
                    "value": None,
                    "count": 0,
                    "interpolated": False,
                })
        return entries

    def _normalize_inputs(self, readings: list[tuple[int, float]]) -> list[tuple[int, float]]:
        sanitized: list[tuple[int, float]] = []
        for item in readings:
            if len(item) != 2:
                continue
            ts = int(item[0])
            val = float(item[1])
            if val != val:
                continue
            sanitized.append((ts, val))
        return sanitized

    def _compute_quality_stats(self, timeline: list[dict]) -> dict:
        raw_count = 0
        interp_count = 0
        missing_count = 0
        min_val = None
        max_val = None
        for row in timeline:
            v = row["value"]
            if v is None:
                missing_count += 1
            else:
                if min_val is None or v < min_val:
                    min_val = v
                if max_val is None or v > max_val:
                    max_val = v
                if row["interpolated"]:
                    interp_count += 1
                else:
                    raw_count += 1
        return {
            "raw_buckets": raw_count,
            "interpolated_buckets": interp_count,
            "missing_buckets": missing_count,
            "min_val": min_val,
            "max_val": max_val,
        }

    def _assemble_timeline(self, buckets: dict[int, tuple[float, int]]) -> list[dict]:
        keys = sorted(buckets.keys())
        timeline: list[dict] = []
        prev_idx = None
        prev_val = None
        for b_idx in keys:
            mean_val, cnt = buckets[b_idx]
            if prev_idx is not None and b_idx - prev_idx > 1:
                gap_rows = self._build_gap_entries(prev_idx, prev_val, b_idx, mean_val)
                timeline.extend(gap_rows)
            timeline.append({
                "bucket_idx": b_idx,
                "bucket_start": self.origin_ms + b_idx * self.bucket_ms,
                "value": round(mean_val, 4),
                "count": cnt,
                "interpolated": False,
            })
            prev_idx = b_idx
            prev_val = mean_val
        self._last_stats = self._compute_quality_stats(timeline)
        return timeline

    def run(self, readings: list[tuple[int, float]]) -> list[dict]:
        sanitized = self._normalize_inputs(readings)
        if not sanitized:
            self._last_stats = self._compute_quality_stats([])
            return []
        deduped = self._dedup_sorted(sanitized)
        cleaned = self._filter_outliers(deduped)
        buckets = self._bucketize(cleaned)
        return self._assemble_timeline(buckets)


def merge_sensor_timeseries(
    readings: list[tuple[int, float]],
    origin_ms: int,
    bucket_ms: int,
    outlier_delta: float,
    max_gap_buckets: int,
) -> list[dict]:
    cleaner = _TimeseriesCleaner(origin_ms, bucket_ms, outlier_delta, max_gap_buckets)
    return cleaner.run(readings)
''',
    reference_solution=r'''class _ExactTimeseriesCleaner:
    def __init__(self, origin_ms: int, bucket_ms: int, outlier_delta: float, max_gap_buckets: int):
        if bucket_ms <= 0:
            raise ValueError("bucket_ms must be positive")
        self.origin_ms = origin_ms
        self.bucket_ms = bucket_ms
        self.outlier_delta = outlier_delta
        self.max_gap_buckets = max(0, max_gap_buckets)

    def _dedup_sorted(self, readings: list[tuple[int, float]]) -> list[tuple[int, float]]:
        ordered = sorted(readings, key=lambda x: x[0])
        merged: list[tuple[int, float]] = []
        cur_ts = ordered[0][0]
        acc = 0.0
        cnt = 0
        for ts, val in ordered:
            if ts == cur_ts:
                acc += float(val)
                cnt += 1
            else:
                merged.append((cur_ts, acc / cnt))
                cur_ts = ts
                acc = float(val)
                cnt = 1
        merged.append((cur_ts, acc / cnt))
        return merged

    def _filter_outliers(self, points: list[tuple[int, float]]) -> list[tuple[int, float]]:
        if not points:
            return []
        kept = [points[0]]
        last_valid = points[0][1]
        for ts, val in points[1:]:
            if abs(val - last_valid) > self.outlier_delta:
                continue
            kept.append((ts, val))
            last_valid = val
        return kept

    def _bucketize(self, points: list[tuple[int, float]]) -> dict[int, tuple[float, int]]:
        groups: dict[int, list] = {}
        origin = self.origin_ms
        step = self.bucket_ms
        for ts, val in points:
            b_idx = (ts - origin) // step
            rec = groups.get(b_idx)
            if rec is None:
                groups[b_idx] = [val, 1]
            else:
                rec[0] += val
                rec[1] += 1
        return {b_idx: (tot / cnt, cnt) for b_idx, (tot, cnt) in groups.items()}

    def _build_gap_entries(self, left_idx: int, left_val: float, right_idx: int, right_val: float) -> list[dict]:
        gap = right_idx - left_idx - 1
        entries: list[dict] = []
        if gap <= 0:
            return entries
        can_interp = gap <= self.max_gap_buckets
        step = (right_val - left_val) / (gap + 1)
        for k in range(1, gap + 1):
            b_idx = left_idx + k
            start_ts = self.origin_ms + b_idx * self.bucket_ms
            entries.append({
                "bucket_idx": b_idx,
                "bucket_start": start_ts,
                "value": round(left_val + step * k, 4) if can_interp else None,
                "count": 0,
                "interpolated": can_interp,
            })
        return entries

    def _assemble_timeline(self, buckets: dict[int, tuple[float, int]]) -> list[dict]:
        keys = sorted(buckets.keys())
        timeline: list[dict] = []
        prev_idx = None
        prev_val = 0.0
        for b_idx in keys:
            mean_val, cnt = buckets[b_idx]
            if prev_idx is not None and b_idx - prev_idx > 1:
                timeline.extend(self._build_gap_entries(prev_idx, prev_val, b_idx, mean_val))
            timeline.append({
                "bucket_idx": b_idx,
                "bucket_start": self.origin_ms + b_idx * self.bucket_ms,
                "value": round(mean_val, 4),
                "count": cnt,
                "interpolated": False,
            })
            prev_idx = b_idx
            prev_val = mean_val
        return timeline

    def run(self, readings: list[tuple[int, float]]) -> list[dict]:
        if not readings:
            return []
        deduped = self._dedup_sorted(readings)
        cleaned = self._filter_outliers(deduped)
        buckets = self._bucketize(cleaned)
        return self._assemble_timeline(buckets)


def merge_sensor_timeseries(
    readings: list[tuple[int, float]],
    origin_ms: int,
    bucket_ms: int,
    outlier_delta: float,
    max_gap_buckets: int,
) -> list[dict]:
    return _ExactTimeseriesCleaner(origin_ms, bucket_ms, outlier_delta, max_gap_buckets).run(readings)
''',
    test_code=r'''def run_basic_tests(func):
    # 乱序、同时间戳去重、单个离群毛刺剔除及 1 格短断档插值
    pts = [(200, 30.0), (0, 10.0), (100, 999.0), (0, 10.0), (250, 30.0)]
    res = func(pts, 0, 100, 25.0, 2)
    assert len(res) == 3
    assert res[0] == {"bucket_idx": 0, "bucket_start": 0, "value": 10.0, "count": 1, "interpolated": False}
    assert res[1] == {"bucket_idx": 1, "bucket_start": 100, "value": 20.0, "count": 0, "interpolated": True}
    assert res[2] == {"bucket_idx": 2, "bucket_start": 200, "value": 30.0, "count": 2, "interpolated": False}


def run_edge_tests(func):
    assert func([], 0, 100, 10.0, 1) == []
    # 1. 连续 3 个离群尖峰：必须全部剔除，不得漏删第 2 个或第 3 个！
    r1 = func([(0, 10.0), (10, 100.0), (20, 200.0), (30, 300.0), (40, 12.0)], 0, 100, 10.0, 0)
    assert len(r1) == 1 and r1[0]["value"] == 11.0 and r1[0]["count"] == 2

    # 2. 负时间戳跨 origin 边界分桶，且大断档 (gap=3 > max_gap=1) 必须全部输出 None
    r2 = func([(950, 10.0), (1350, 50.0)], 1000, 100, 100.0, 1)
    assert [x["bucket_idx"] for x in r2] == [-1, 0, 1, 2, 3]
    assert r2[0]["bucket_start"] == 900 and r2[0]["value"] == 10.0
    assert all(x["value"] is None and x["interpolated"] is False for x in r2[1:4])
    assert r2[4]["value"] == 50.0


def run_perf_test(func):
    import random
    import time
    import tracemalloc

    rng = random.Random(202604)
    readings = []
    val = 50.0
    for i in range(40000):
        ts = (i - 5000) * 20
        v = 9999.0 if (i % 17 in (5, 6)) else (val + rng.uniform(-1.0, 1.0))
        if i % 17 not in (5, 6):
            val = v
        readings.append((ts, v))
    rng.shuffle(readings)

    t0 = time.perf_counter()
    res = func(readings, 0, 100, 10.0, 3)
    dt = time.perf_counter() - t0
    assert len(res) > 5000
    assert dt < 0.75, f"耗时过长: {dt:.3f}s"

    tracemalloc.start()
    try:
        res2 = func(readings[:8000], 0, 100, 10.0, 3)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert len(res2) > 500
    assert peak < 28 * 1024 * 1024, f"峰值内存超标: {peak / (1024 * 1024):.1f}MB"
''',
)


# ============================================================================
# BUG_05 (Extreme): 限价订单簿撮合与冰山单静默错序
# ============================================================================
add(
    id="BUG_05",
    difficulty="Extreme",
    title="限价撮合与冰山单静默错序",
    entry_point="route_order_matching",
    prompt=r'''请修复遗留限价订单簿撮合引擎中的隐蔽静默缺陷（代码运行不崩溃，但冰山单补量时时间优先权出错，且自成交保护撤单后会虚增档位挂单深度）。函数签名：

def route_order_matching(events: list[dict]) -> dict:

业务规约与修复要求：
1. 事件类型 events 按序执行：
   - "LIMIT": 普通限价单 {"type": "LIMIT", "order_id": str, "trader": str, "side": "BUY"|"SELL", "price": int, "qty": int}
   - "ICEBERG": 冰山单 {"type": "ICEBERG", "order_id": str, "trader": str, "side": "BUY"|"SELL", "price": int, "qty": int (总数量), "peak": int (单次展示最大数量)}
     进簿时初始可见量 visible = min(qty, peak)，隐藏余量 hidden = qty - visible。
   - "CANCEL": 撤单 {"type": "CANCEL", "order_id": str}（若尚未完全成交或未取消，同时清理剩余 visible 与 hidden）。
2. 撮合与优先级规约：
   - 主动来单优先与对手盘最优价格档位（BUY 找最低卖价、SELL 找最高买价）撮合；同一价格档位严格按时间优先（FIFO）排队。
   - 成交价取被动挂单的价格。每笔成交记录 {"buy_id", "sell_id", "price", "qty"}。
   - 主动单无法全部立即成交时，剩余部分按 LIMIT 或 ICEBERG 规约入簿挂单。
3. 必须修复的两处隐蔽静默缺陷：
   - 缺陷 1（冰山单补货时间优先级错位）：当被动冰山单的当前可见片（visible）被全部吃掉且 hidden > 0 时，它必须从原队列位置出队，并按新的展示片 visible = min(hidden, peak) **重新排到同价格档位队列末尾（队尾 FIFO）**，不可一直霸占队头插队！特别地，当同价位同时存在连续多次部分撮合时，每一片消耗完后都要放到队尾并让后续同价挂单先成交。
   - 缺陷 2（自成交保护撤单漏更新档位深度 level_qty）：若主动单在撮合过程中遇到同 trader 的对手盘挂单（自成交保护 STP），必须取消该被动挂单（整单含 hidden 一并作废），将其从对应价格档位摘除，并**准确从该价格档位的公开汇总深度 level_qty 中扣除其剩余可见量**（同时若该档位因此再无活跃挂单，及时清理档位），随后主动单继续与下一个对手单撮合！
4. 返回字典：
   {"trades": list[dict], "book": {"BUY": list[tuple[int, int]], "SELL": list[tuple[int, int]]}, "cancelled": list[str], "resting": dict[str, dict]}
   其中 book["BUY"] 按价格降序返回 [(price, total_visible_qty), ...]，book["SELL"] 按价格升序返回 [(price, total_visible_qty), ...]（不含总量为 0 的空档位）。resting 记录仍在簿上的活跃挂单 {"side", "price", "visible", "hidden"}。

示例：
S1(SELL, price=100, qty=10, peak=4, trader=A) 与 S2(SELL, price=100, qty=5, trader=B) 先后挂入；
随后 BUY(price=100, qty=7, trader=C) 进入：先吃掉 S1 首片 4 股，S1 补第 2 片(4股)移至 S2 后面，故剩下 3 股从 S2 成交！''',
    buggy_code=r'''from collections import deque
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
                    q.popleft()
                    self._cancel_resting(head, deduct_depth=False)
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
''',
    reference_solution=r'''from collections import deque
import heapq


class _ExactOrderBookEngine:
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

    @staticmethod
    def _price_crosses(incoming_side: str, my_price: int, opp_price: int) -> bool:
        return my_price >= opp_price if incoming_side == "BUY" else my_price <= opp_price

    def _cancel_resting(self, order: dict) -> None:
        if not order["active"]:
            return
        order["active"] = False
        side = order["side"]
        price = order["price"]
        levels, qty_map, _ = self._level_map(side)
        qty_map[price] = max(0, qty_map.get(price, 0) - order["visible"])
        order["visible"] = 0
        order["hidden"] = 0
        self.cancelled.append(order["order_id"])
        q = levels.get(price)
        if q is not None:
            while q and not q[0]["active"]:
                q.popleft()
            if not q or qty_map.get(price, 0) == 0:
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
                    q.popleft()
                    self._cancel_resting(head)
                    continue
                take = head["visible"] if head["visible"] < rem else rem
                head["visible"] -= take
                opp_qty_map[best_p] -= take
                rem -= take
                self._record_trade(order_id, side, head, take)
                if head["visible"] == 0:
                    q.popleft()
                    if head["hidden"] > 0:
                        replenish = min(head["hidden"], head["peak"])
                        head["hidden"] -= replenish
                        head["visible"] = replenish
                        opp_qty_map[best_p] += replenish
                        q.append(head)
                    else:
                        head["active"] = False
            while q and not q[0]["active"]:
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
                    self._cancel_resting(ord_obj)
            elif etype in ("LIMIT", "ICEBERG"):
                oid = ev["order_id"]
                if oid in self.orders:
                    continue
                qty = int(ev.get("qty", 0))
                if qty <= 0:
                    continue
                peak = int(ev["peak"]) if etype == "ICEBERG" else None
                self._match_incoming(oid, ev["trader"], ev["side"], int(ev["price"]), qty, peak)

        buys = sorted(((p, q) for p, q in self.buy_qty.items() if q > 0), key=lambda x: -x[0])
        sells = sorted(((p, q) for p, q in self.sell_qty.items() if q > 0), key=lambda x: x[0])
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
    return _ExactOrderBookEngine().process(events)
''',
    test_code=r'''def run_basic_tests(func):
    evs = [
        {"type": "LIMIT", "order_id": "S1", "trader": "T1", "side": "SELL", "price": 100, "qty": 5},
        {"type": "LIMIT", "order_id": "S2", "trader": "T2", "side": "SELL", "price": 105, "qty": 8},
        {"type": "LIMIT", "order_id": "B1", "trader": "T3", "side": "BUY", "price": 102, "qty": 7},
        {"type": "CANCEL", "order_id": "S2"},
    ]
    res = func(evs)
    assert res["trades"] == [{"buy_id": "B1", "sell_id": "S1", "price": 100, "qty": 5}]
    assert res["book"] == {"BUY": [(102, 2)], "SELL": []}
    assert res["cancelled"] == ["S2"]


def run_edge_tests(func):
    # 1. 冰山单耗尽首片后必须排回同价格档位队尾，不可插队抢在 S2 之前
    evs1 = [
        {"type": "ICEBERG", "order_id": "S1_ICE", "trader": "A", "side": "SELL", "price": 100, "qty": 10, "peak": 4},
        {"type": "LIMIT", "order_id": "S2_REG", "trader": "B", "side": "SELL", "price": 100, "qty": 5},
        {"type": "LIMIT", "order_id": "B_BIG", "trader": "C", "side": "BUY", "price": 100, "qty": 7},
    ]
    r1 = func(evs1)
    assert [(t["sell_id"], t["qty"]) for t in r1["trades"]] == [("S1_ICE", 4), ("S2_REG", 3)]
    assert r1["book"]["SELL"] == [(100, 6)]  # S2剩2 + S1_ICE第二片展示4

    # 2. 自成交保护（STP）触发撤单后，档位汇总深度 level_qty 必须准确同步扣除
    evs2 = [
        {"type": "ICEBERG", "order_id": "S_SELF", "trader": "A", "side": "SELL", "price": 100, "qty": 10, "peak": 4},
        {"type": "LIMIT", "order_id": "S_OTHER", "trader": "B", "side": "SELL", "price": 100, "qty": 3},
        {"type": "LIMIT", "order_id": "B_SELF", "trader": "A", "side": "BUY", "price": 100, "qty": 1},
    ]
    r2 = func(evs2)
    assert r2["cancelled"] == ["S_SELF"]
    assert r2["trades"] == [{"buy_id": "B_SELF", "sell_id": "S_OTHER", "price": 100, "qty": 1}]
    assert r2["book"]["SELL"] == [(100, 2)]  # 若漏减深度则会误算为 6！


def run_perf_test(func):
    import time
    import tracemalloc

    events = []
    for i in range(6000):
        side = "SELL" if (i & 1) == 0 else "BUY"
        price = 1000 + (i % 50)
        if i % 7 == 0:
            events.append({"type": "ICEBERG", "order_id": f"O_{i}", "trader": f"T_{i % 10}",
                           "side": side, "price": price, "qty": 20, "peak": 5})
        else:
            events.append({"type": "LIMIT", "order_id": f"O_{i}", "trader": f"T_{i % 10}",
                           "side": side, "price": price, "qty": 7})
        if i > 10 and i % 9 == 0:
            events.append({"type": "CANCEL", "order_id": f"O_{i - 5}"})

    t0 = time.perf_counter()
    res = func(events)
    dt = time.perf_counter() - t0
    assert len(res["trades"]) > 0
    assert dt < 0.75, f"耗时过长: {dt:.3f}s"

    tracemalloc.start()
    try:
        res2 = func(events[:1500])
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert len(res2["trades"]) > 0
    assert peak < 28 * 1024 * 1024, f"峰值内存超标: {peak / (1024 * 1024):.1f}MB"
''',
)
