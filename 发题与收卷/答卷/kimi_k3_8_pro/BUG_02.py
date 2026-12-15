from copy import deepcopy


class _InventoryEngine:
    def __init__(self, initial_batches):
        self.batches = {}
        self.reservations = {}
        self.shortages = []
        self.total_shipped = 0
        for batch in initial_batches:
            copied = deepcopy(batch)
            copied.setdefault("reserved", 0)
            copied["attrs"] = deepcopy(batch.get("attrs", {}))
            self.batches[(copied["warehouse"], copied["batch_id"])] = copied

    def _available(self, record):
        return record["qty"] - record["reserved"]

    def _collect_candidates(self, warehouse, sku):
        matched = []
        for key, record in self.batches.items():
            if record["warehouse"] == warehouse and record["sku"] == sku:
                if not record.get("attrs", {}).get("quarantine", False):
                    matched.append((key, record))
        matched.sort(key=lambda item: (item[1]["expiry"], item[0][1]))
        return matched

    def _handle_inbound(self, operation):
        key = (operation["warehouse"], operation["batch_id"])
        quantity = int(operation.get("qty", 0))
        if quantity <= 0:
            return
        if key in self.batches:
            self.batches[key]["qty"] += quantity
            return
        self.batches[key] = {
            "batch_id": operation["batch_id"],
            "warehouse": operation["warehouse"],
            "sku": operation["sku"],
            "expiry": operation["expiry"],
            "qty": quantity,
            "reserved": 0,
            "attrs": deepcopy(operation.get("attrs", {})),
        }

    def _handle_reserve(self, operation):
        request_id = operation["req_id"]
        warehouse = operation["warehouse"]
        sku = operation["sku"]
        needed = int(operation.get("qty", 0))
        if needed <= 0 or request_id in self.reservations:
            return
        remaining = needed
        allocations = {}
        for (_, batch_id), record in self._collect_candidates(warehouse, sku):
            available = self._available(record)
            if available <= 0:
                continue
            taken = min(available, remaining)
            record["reserved"] += taken
            allocations[batch_id] = allocations.get(batch_id, 0) + taken
            remaining -= taken
            if remaining == 0:
                break
        allocated = needed - remaining
        status = "RESERVED" if remaining == 0 else ("PARTIAL" if allocated else "FAILED")
        self.reservations[request_id] = {
            "warehouse": warehouse,
            "sku": sku,
            "status": status,
            "requested": needed,
            "allocated": allocated,
            "allocations": allocations,
        }
        if remaining > 0:
            self.shortages.append({
                "req_id": request_id,
                "warehouse": warehouse,
                "sku": sku,
                "shortage": remaining,
            })

    def _handle_release(self, operation):
        reservation = self.reservations.get(operation["req_id"])
        if reservation is None or reservation["status"] in ("SHIPPED", "RELEASED"):
            return
        warehouse = reservation["warehouse"]
        for batch_id, count in reservation["allocations"].items():
            record = self.batches.get((warehouse, batch_id))
            if record is not None:
                record["reserved"] = max(0, record["reserved"] - count)
        reservation["status"] = "RELEASED"

    def _handle_ship(self, operation):
        request_id = operation.get("req_id")
        if request_id and request_id in self.reservations:
            reservation = self.reservations[request_id]
            if reservation["status"] in ("SHIPPED", "RELEASED"):
                return
            warehouse = reservation["warehouse"]
            shipped = 0
            for batch_id, count in reservation["allocations"].items():
                record = self.batches.get((warehouse, batch_id))
                if record is not None:
                    actual = min(count, record["qty"])
                    record["qty"] -= actual
                    record["reserved"] = max(0, record["reserved"] - actual)
                    shipped += actual
            reservation["status"] = "SHIPPED"
            self.total_shipped += shipped
            return
        if operation.get("immediate", False):
            warehouse = operation["warehouse"]
            sku = operation["sku"]
            remaining = int(operation.get("qty", 0))
            if remaining <= 0:
                return
            for _, record in self._collect_candidates(warehouse, sku):
                available = self._available(record)
                if available <= 0:
                    continue
                taken = min(available, remaining)
                record["qty"] -= taken
                remaining -= taken
                self.total_shipped += taken
                if remaining == 0:
                    break

    def _handle_transfer(self, operation):
        from_warehouse = operation["from_warehouse"]
        to_warehouse = operation["to_warehouse"]
        source_id = operation["batch_id"]
        destination_id = operation.get("new_batch_id", source_id)
        requested = int(operation.get("qty", 0))
        source = self.batches.get((from_warehouse, source_id))
        if source is None or requested <= 0:
            return
        available = self._available(source)
        if available <= 0:
            return
        moved = min(available, requested)
        source["qty"] -= moved
        destination_key = (to_warehouse, destination_id)
        if destination_key in self.batches:
            destination = self.batches[destination_key]
            destination["qty"] += moved
        else:
            destination = {
                "batch_id": destination_id,
                "warehouse": to_warehouse,
                "sku": source["sku"],
                "expiry": source["expiry"],
                "qty": moved,
                "reserved": 0,
                "attrs": deepcopy(source["attrs"]),
            }
            self.batches[destination_key] = destination
        updates = operation.get("attr_updates")
        if updates:
            destination["attrs"].update(deepcopy(updates))
        add_tags = operation.get("add_tags")
        if add_tags:
            destination["attrs"].setdefault("tags", []).extend(deepcopy(add_tags))

    def run(self, operations):
        for operation in operations:
            kind = operation.get("op")
            if kind == "INBOUND":
                self._handle_inbound(operation)
            elif kind == "RESERVE":
                self._handle_reserve(operation)
            elif kind == "RELEASE":
                self._handle_release(operation)
            elif kind == "SHIP":
                self._handle_ship(operation)
            elif kind == "TRANSFER":
                self._handle_transfer(operation)
        batches = {
            key: {
                "warehouse": record["warehouse"],
                "sku": record["sku"],
                "expiry": record["expiry"],
                "qty": record["qty"],
                "reserved": record["reserved"],
                "attrs": deepcopy(record["attrs"]),
            }
            for key, record in self.batches.items()
        }
        reservations = {
            request_id: {
                "status": reservation["status"],
                "requested": reservation["requested"],
                "allocated": reservation["allocated"],
                "allocations": dict(reservation["allocations"]),
            }
            for request_id, reservation in self.reservations.items()
        }
        return {
            "batches": batches,
            "reservations": reservations,
            "shortages": deepcopy(self.shortages),
            "total_shipped": self.total_shipped,
        }


def reconcile_inventory_batches(initial_batches: list[dict], operations: list[dict]) -> dict:
    return _InventoryEngine(initial_batches).run(operations)
