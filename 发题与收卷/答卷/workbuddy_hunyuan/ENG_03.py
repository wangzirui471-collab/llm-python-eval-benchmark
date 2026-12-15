_FIELDS = ("state", "amount", "paid", "refunded", "version")


def run_order_fsm(orders: dict[str, dict], commands: list[dict]) -> dict:
    state = {}
    for oid, o in orders.items():
        d = {k: o[k] for k in _FIELDS}
        d["_pending"] = 0
        d["_base"] = None
        state[oid] = d

    seen: dict[str, str] = {}
    results = []
    for cmd in commands:
        cid = cmd.get("cmd_id")
        oid = cmd.get("order_id")
        o = state.get(oid)
        if cid in seen:
            results.append({
                "cmd_id": cid,
                "status": "IDEMPOTENT_HIT",
                "state": o["state"] if o else None,
                "version": o["version"] if o else None,
            })
            continue
        if o is None:
            seen[cid] = "NOT_FOUND"
            results.append({"cmd_id": cid, "status": "NOT_FOUND", "state": None, "version": None})
            continue

        event = cmd.get("event")
        payload = cmd.get("payload") or {}
        exp = cmd.get("expected_version")
        if exp is not None and exp != o["version"]:
            status = "CONFLICT"
        else:
            st = o["state"]
            status = "INVALID_TRANSITION"
            if event == "PAY":
                if st == "CREATED":
                    amt = payload.get("amount", 0)
                    if amt > 0:
                        o["paid"] += amt
                        o["version"] += 1
                        if o["paid"] >= o["amount"]:
                            o["state"] = "PAID"
                            status = "OK"
                        else:
                            status = "PARTIAL_PAY"
                    else:
                        status = "GUARD_FAILED"
            elif event == "CANCEL":
                if st == "CREATED":
                    if o["paid"] == 0:
                        o["state"] = "CANCELLED"
                        o["version"] += 1
                        status = "OK"
                    else:
                        status = "GUARD_FAILED"
            elif event == "PACK":
                if st == "PAID":
                    o["state"] = "PACKED"
                    o["version"] += 1
                    status = "OK"
            elif event == "SHIP":
                if st == "PACKED":
                    tracking = payload.get("tracking")
                    if isinstance(tracking, str) and tracking.strip():
                        o["state"] = "SHIPPED"
                        o["version"] += 1
                        status = "OK"
                    else:
                        status = "GUARD_FAILED"
            elif event == "DELIVER":
                if st == "SHIPPED":
                    o["state"] = "DELIVERED"
                    o["version"] += 1
                    status = "OK"
            elif event == "REQUEST_REFUND":
                if st in ("PAID", "PACKED", "DELIVERED", "PARTIAL_REFUNDED"):
                    amt = payload.get("amount", 0)
                    if 0 < amt <= o["paid"] - o["refunded"]:
                        o["_base"] = st
                        o["_pending"] = amt
                        o["state"] = "REFUNDING"
                        o["version"] += 1
                        status = "OK"
                    else:
                        status = "GUARD_FAILED"
            elif event == "APPROVE_REFUND":
                if st == "REFUNDING":
                    o["refunded"] += o["_pending"]
                    o["_pending"] = 0
                    o["state"] = "REFUNDED" if o["refunded"] >= o["paid"] else "PARTIAL_REFUNDED"
                    o["version"] += 1
                    status = "OK"
            elif event == "REJECT_REFUND":
                if st == "REFUNDING":
                    o["_pending"] = 0
                    o["state"] = o["_base"] if o["_base"] is not None else "PARTIAL_REFUNDED"
                    o["version"] += 1
                    status = "OK"
        seen[cid] = status
        results.append({
            "cmd_id": cid,
            "status": status,
            "state": o["state"],
            "version": o["version"],
        })

    return {
        "orders": {oid: {k: o[k] for k in _FIELDS} for oid, o in state.items()},
        "results": results,
    }
