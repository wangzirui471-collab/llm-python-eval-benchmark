import copy


class _InventoryEngine:
    def __init__(self, initial_batches: list):
        self.batches: dict = {}
        self.sku_index: dict = {}
        self.reservations: dict = {}
        self.shortages: list = []
        self.total_shipped = 0
        for b in initial_batches or []:
            key = (b["warehouse"], b["batch_id"])
            # 缺陷 1 修复：整条记录深拷贝，嵌套 attrs（多层可变结构）必须与调用方输入完全隔离
            copied = copy.deepcopy(dict(b))
            copied.setdefault("reserved", 0)
            copied.setdefault("attrs", {})
            copied["qty"] = int(copied.get("qty", 0))
            copied["reserved"] = int(copied.get("reserved", 0))
            copied["attrs"] = copy.deepcopy(copied.get("attrs") or {})
            self.batches[key] = copied
            self.sku_index.setdefault(
                (copied["warehouse"], copied["sku"]), set()
            ).add(key)

    def _index_add(self, key: tuple, warehouse: str, sku: str) -> None:
        self.sku_index.setdefault((warehouse, sku), set()).add(key)

    @staticmethod
    def _available(rec: dict) -> int:
        return rec["qty"] - rec["reserved"]

    def _collect_candidates(self, warehouse: str, sku: str) -> list:
        # 性能修复：按 (warehouse, sku) 走索引，避免每次操作全量扫描所有批次
        matched = []
        for key in self.sku_index.get((warehouse, sku), ()):
            rec = self.batches.get(key)
            if rec is None:
                continue
            if rec["warehouse"] != warehouse or rec["sku"] != sku:
                continue
            attrs = rec.get("attrs") or {}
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
            # 合并：仅叠加物理量，既有 reserved 与 attrs 原样保留
            self.batches[key]["qty"] += qty
            return
        self.batches[key] = {
            "batch_id": bid,
            "warehouse": wh,
            "sku": op["sku"],
            "expiry": op["expiry"],
            "qty": qty,
            "reserved": 0,
            "attrs": copy.deepcopy(op.get("attrs") or {}),
        }
        self._index_add(key, wh, op["sku"])

    def _handle_reserve(self, op: dict) -> None:
        req_id = op["req_id"]
        wh = op["warehouse"]
        sku = op["sku"]
        need = int(op.get("qty", 0))
        if need <= 0 or req_id in self.reservations:
            return
        candidates = self._collect_candidates(wh, sku)
        rem = need
        allocs: dict = {}
        for (_, bid), rec in candidates:
            if rem == 0:
                break
            avail = self._available(rec)
            # 缺陷 2 修复：零可用量的幽灵批次必须跳过（continue），绝不可 break 提前中断
            if avail <= 0:
                continue
            take = avail if avail < rem else rem
            rec["reserved"] += take
            allocs[bid] = allocs.get(bid, 0) + take
            rem -= take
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
            for (_, _bid), rec in self._collect_candidates(wh, sku):
                if rem == 0:
                    break
                avail = self._available(rec)
                if avail <= 0:
                    continue
                take = avail if avail < rem else rem
                rec["qty"] -= take
                rem -= take
                self.total_shipped += take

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
            # 缺陷 1 修复：拆分新批次时对 attrs 深拷贝，后续 attr_updates / add_tags
            # 只能作用于目标仓副本，绝不能污染原仓剩余批次与原始输入。
            dst = {
                "batch_id": dst_bid,
                "warehouse": to_wh,
                "sku": src["sku"],
                "expiry": src["expiry"],
                "qty": move_qty,
                "reserved": 0,
                "attrs": copy.deepcopy(src.get("attrs") or {}),
            }
            self.batches[dst_key] = dst
            self._index_add(dst_key, to_wh, dst["sku"])
        updates = op.get("attr_updates")
        if updates:
            dst["attrs"].update(copy.deepcopy(dict(updates)))
        add_tags = op.get("add_tags")
        if add_tags:
            tags = dst["attrs"].setdefault("tags", [])
            if not isinstance(tags, list):
                tags = list(tags)
                dst["attrs"]["tags"] = tags
            tags.extend(list(add_tags))

    def run(self, operations: list) -> dict:
        for op in operations or []:
            if not isinstance(op, dict):
                continue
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
                "attrs": copy.deepcopy(rec.get("attrs") or {}),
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
    initial_batches: list,
    operations: list,
) -> dict:
    engine = _InventoryEngine(initial_batches)
    return engine.run(operations)
