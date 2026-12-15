def run_order_fsm(orders: dict[str, dict], commands: list[dict]) -> dict:
    state = {}
    for oid, o in orders.items():
        state[oid] = {
            "state": o["state"],
            "amount": o["amount"],
            "paid": o["paid"],
            "refunded": o["refunded"],
            "version": o["version"],
            "pending": 0,
            "base": None,
        }

    seen = set()
    results = []

    for cmd in commands:
        cid = cmd.get("cmd_id")
        oid = cmd.get("order_id")
        event = cmd.get("event")
        payload = cmd.get("payload")
        if not isinstance(payload, dict):
            payload = {}
        exp = cmd.get("expected_version")

        if cid in seen:
            o = state.get(oid)
            if o is None:
                results.append({"cmd_id": cid, "status": "IDEMPOTENT_HIT",
                                "state": None, "version": None})
            else:
                results.append({"cmd_id": cid, "status": "IDEMPOTENT_HIT",
                                "state": o["state"], "version": o["version"]})
            continue
        seen.add(cid)

        o = state.get(oid)
        if o is None:
            results.append({"cmd_id": cid, "status": "NOT_FOUND",
                            "state": None, "version": None})
            continue

        if exp is not None and exp != o["version"]:
            results.append({"cmd_id": cid, "status": "CONFLICT",
                            "state": o["state"], "version": o["version"]})
            continue

        st = o["state"]
        status = "INVALID_TRANSITION"

        if event == "PAY":
            if st == "CREATED":
                amt = payload.get("amount", 0)
                if isinstance(amt, bool) or not isinstance(amt, (int, float)) or not (amt > 0):
                    status = "GUARD_FAILED"
                else:
                    o["paid"] += amt
                    o["version"] += 1
                    if o["paid"] >= o["amount"]:
                        o["state"] = "PAID"
                        status = "OK"
                    else:
                        status = "PARTIAL_PAY"

        elif event == "CANCEL":
            if st == "CREATED":
                if o["paid"] != 0:
                    status = "GUARD_FAILED"
                else:
                    o["state"] = "CANCELLED"
                    o["version"] += 1
                    status = "OK"

        elif event == "PACK":
            if st == "PAID":
                o["state"] = "PACKED"
                o["version"] += 1
                status = "OK"

        elif event == "SHIP":
            if st == "PACKED":
                tr = payload.get("tracking")
                if not isinstance(tr, str) or not tr.strip():
                    status = "GUARD_FAILED"
                else:
                    o["state"] = "SHIPPED"
                    o["version"] += 1
                    status = "OK"

        elif event == "DELIVER":
            if st == "SHIPPED":
                o["state"] = "DELIVERED"
                o["version"] += 1
                status = "OK"

        elif event == "REQUEST_REFUND":
            if st in ("PAID", "PACKED", "DELIVERED", "PARTIAL_REFUNDED"):
                amt = payload.get("amount", 0)
                if isinstance(amt, bool) or not isinstance(amt, (int, float)) \
                        or not (0 < amt <= o["paid"] - o["refunded"]):
                    status = "GUARD_FAILED"
                else:
                    o["base"] = st
                    o["pending"] = amt
                    o["state"] = "REFUNDING"
                    o["version"] += 1
                    status = "OK"

        elif event == "APPROVE_REFUND":
            if st == "REFUNDING":
                o["refunded"] += o["pending"]
                o["pending"] = 0
                o["base"] = None
                o["state"] = "REFUNDED" if o["refunded"] >= o["paid"] else "PARTIAL_REFUNDED"
                o["version"] += 1
                status = "OK"

        elif event == "REJECT_REFUND":
            if st == "REFUNDING":
                o["pending"] = 0
                if o["base"] is not None:
                    o["state"] = o["base"]
                o["base"] = None
                o["version"] += 1
                status = "OK"

        results.append({"cmd_id": cid, "status": status,
                        "state": o["state"], "version": o["version"]})

    out = {}
    for oid, o in state.items():
        out[oid] = {
            "state": o["state"],
            "amount": o["amount"],
            "paid": o["paid"],
            "refunded": o["refunded"],
            "version": o["version"],
        }

    return {"orders": out, "results": results}
