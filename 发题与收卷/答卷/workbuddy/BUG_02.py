import copy


class _InventoryEngine:
    def __init__(self, initial_batches: list[dict]):
        self.batches: dict[tuple[str, str], dict] = {}
        self.reservations: dict[str, dict] = {}
        self.shortages: list[dict] = []
        self.total_shipped = 0
        for b in initial_batches:
            key = (b["warehouse"], b["batch_id"])
            copied = dict(b)
            copied.setdefault("reserved", 0)
            # deep-copy isolation of nested attrs (lists / nested dicts)
            copied["attrs"] = copy.deepcopy(b.get("attrs", {}))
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
                continue  # ghost batch: keep looking at later-expiry batches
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
                    actual = min(cnt, rec["qty"], rec["reserved"])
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
                    continue  # ghost batch: keep looking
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
        if "transfer_qty" in op:
            tqty = int(op.get("transfer_qty", 0))
        else:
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
        if dst_key in self.batches and dst_key != src_key:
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
                "attrs": copy.deepcopy(src["attrs"]),  # isolated copy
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
    engine = _InventoryEngine(initial_batches)
    return engine.run(operations)
