from collections import deque
from copy import deepcopy
from decimal import Decimal, ROUND_HALF_UP, localcontext
import hashlib
import heapq


def reconcile_inventory_batches(initial_batches: list[dict], operations: list[dict]) -> dict:
    batches = {}
    reservations = {}
    shortages = []
    total_shipped = 0
    for batch in initial_batches:
        record = deepcopy(batch)
        record.setdefault("reserved", 0)
        record.setdefault("attrs", {})
        batches[(record["warehouse"], record["batch_id"])] = record

    def available(record):
        return record["qty"] - record["reserved"]

    def candidates(warehouse, sku):
        rows = [(key, record) for key, record in batches.items()
                if record["warehouse"] == warehouse and record["sku"] == sku
                and not record.get("attrs", {}).get("quarantine", False)
                and available(record) > 0]
        rows.sort(key=lambda item: (item[1]["expiry"], item[0][1]))
        return rows

    for op in operations:
        kind = op.get("op")
        if kind == "INBOUND":
            key = (op["warehouse"], op["batch_id"])
            qty = int(op.get("qty", 0))
            if qty <= 0:
                continue
            if key in batches:
                batches[key]["qty"] += qty
            else:
                batches[key] = {
                    "batch_id": op["batch_id"], "warehouse": op["warehouse"],
                    "sku": op["sku"], "expiry": op["expiry"], "qty": qty,
                    "reserved": 0, "attrs": deepcopy(op.get("attrs", {})),
                }
        elif kind == "RESERVE":
            request_id = op["req_id"]
            need = int(op.get("qty", 0))
            if need <= 0 or request_id in reservations:
                continue
            remaining = need
            allocations = {}
            for (_, batch_id), record in candidates(op["warehouse"], op["sku"]):
                take = min(remaining, available(record))
                record["reserved"] += take
                allocations[batch_id] = allocations.get(batch_id, 0) + take
                remaining -= take
                if remaining == 0:
                    break
            allocated = need - remaining
            status = "RESERVED" if remaining == 0 else ("PARTIAL" if allocated else "FAILED")
            reservations[request_id] = {
                "status": status, "requested": need, "allocated": allocated,
                "allocations": allocations, "_warehouse": op["warehouse"],
            }
            if remaining:
                shortages.append({"req_id": request_id, "warehouse": op["warehouse"],
                                  "sku": op["sku"], "shortage": remaining})
        elif kind == "RELEASE":
            reservation = reservations.get(op["req_id"])
            if reservation is None or reservation["status"] in ("SHIPPED", "RELEASED"):
                continue
            warehouse = next((record["warehouse"] for record in batches.values()
                              if record["batch_id"] in reservation["allocations"]
                              and (record["warehouse"], record["batch_id"]) in batches), None)
            # Reservations store allocations by batch id; recover warehouse from
            # the operation history recorded below when necessary.
            warehouse = reservation.get("_warehouse", warehouse)
            for batch_id, amount in reservation["allocations"].items():
                record = batches.get((warehouse, batch_id))
                if record is not None:
                    record["reserved"] = max(0, record["reserved"] - amount)
            reservation["status"] = "RELEASED"
        elif kind == "SHIP":
            request_id = op.get("req_id")
            reservation = reservations.get(request_id)
            if reservation is not None:
                if reservation["status"] in ("SHIPPED", "RELEASED"):
                    continue
                warehouse = reservation["_warehouse"]
                for batch_id, amount in reservation["allocations"].items():
                    record = batches.get((warehouse, batch_id))
                    if record is not None:
                        actual = min(amount, record["qty"])
                        record["qty"] -= actual
                        record["reserved"] = max(0, record["reserved"] - actual)
                        total_shipped += actual
                reservation["status"] = "SHIPPED"
            elif op.get("immediate", False):
                remaining = int(op.get("qty", 0))
                for _, record in candidates(op["warehouse"], op["sku"]):
                    take = min(remaining, available(record))
                    record["qty"] -= take
                    total_shipped += take
                    remaining -= take
                    if remaining == 0:
                        break
        elif kind == "TRANSFER":
            source = batches.get((op["from_warehouse"], op["batch_id"]))
            if source is None:
                continue
            amount = min(int(op.get("qty", 0)), available(source))
            if amount <= 0:
                continue
            source["qty"] -= amount
            destination_key = (op["to_warehouse"], op.get("new_batch_id", op["batch_id"]))
            if destination_key in batches:
                destination = batches[destination_key]
                destination["qty"] += amount
            else:
                destination = {
                    "batch_id": destination_key[1], "warehouse": destination_key[0],
                    "sku": source["sku"], "expiry": source["expiry"], "qty": amount,
                    "reserved": 0, "attrs": deepcopy(source["attrs"]),
                }
                batches[destination_key] = destination
            if op.get("attr_updates"):
                destination["attrs"].update(deepcopy(op["attr_updates"]))
            if op.get("add_tags"):
                tags = destination["attrs"].setdefault("tags", [])
                tags.extend(deepcopy(op["add_tags"]))

    # Recover warehouse for reservations from their allocation records.  The
    # private field is stripped from the public result.
    for request_id, reservation in reservations.items():
        if "_warehouse" not in reservation:
            # In normal operation it was set at reservation time.  This fallback
            # supports a reservation whose batches have since all been removed.
            reservation["_warehouse"] = ""
    clean_reservations = {}
    for request_id, reservation in reservations.items():
        clean_reservations[request_id] = {
            "status": reservation["status"], "requested": reservation["requested"],
            "allocated": reservation["allocated"], "allocations": dict(reservation["allocations"]),
        }
    clean_batches = {}
    for key, record in batches.items():
        clean_batches[key] = {
            "warehouse": record["warehouse"], "sku": record["sku"],
            "expiry": record["expiry"], "qty": record["qty"],
            "reserved": record["reserved"], "attrs": record["attrs"],
        }
    return {"batches": clean_batches, "reservations": clean_reservations,
            "shortages": shortages, "total_shipped": total_shipped}
