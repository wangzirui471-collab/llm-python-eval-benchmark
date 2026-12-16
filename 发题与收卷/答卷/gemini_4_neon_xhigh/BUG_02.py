import copy


class _InventoryEngine:
    def __init__(self, initial_batches: list[dict]):
        self.batches: dict[tuple[str, str], dict] = {}
        self.reservations: dict[str, dict] = {}
        self.shortages: list[dict] = []
        self.total_shipped = 0
        for b in initial_batches:
            key = (b["warehouse"], b["batch_id"])
            copied = {
                "batch_id": b["batch_id"],
                "warehouse": b["warehouse"],
                "sku": b["sku"],
                "expiry": b["expiry"],
                "qty": int(b["qty"]),
                "reserved": int(b.get("reserved", 0)),
                "attrs": copy.deepcopy(b.get("attrs", {})),
            }
            self.batches[key] = copied

    def _available(self, rec: dict) -> int:
        return rec["qty"] - rec["reserved"]

    def _collect_candidates(self, warehouse: str, sku: str) -> list[tuple[tuple[str, str], dict]]:
        matched = []
        for key, rec in self.batches.items():
            if rec["warehouse"] == warehouse and rec["sku"] == sku:
                if not rec.get("attrs", {}).get("quarantine", False):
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
        src = self.batches.get((from_wh, src_bid))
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
            tags.extend(list(add_tags))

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
        clean_batches = {
            key: {
                "warehouse": rec["warehouse"],
                "sku": rec["sku"],
                "expiry": rec["expiry"],
                "qty": rec["qty"],
                "reserved": rec["reserved"],
                "attrs": copy.deepcopy(rec["attrs"]),
            }
            for key, rec in self.batches.items()
        }
        clean_res = {
            rid: {
                "status": res["status"],
                "requested": res["requested"],
                "allocated": res["allocated"],
                "allocations": dict(res["allocations"]),
            }
            for rid, res in self.reservations.items()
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
    return _InventoryEngine(initial_batches).run(operations)
