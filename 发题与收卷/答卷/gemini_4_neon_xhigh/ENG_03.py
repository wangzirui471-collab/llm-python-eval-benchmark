def run_order_fsm(orders: dict[str, dict], commands: list[dict]) -> dict:
    state_map: dict[str, dict] = {}
    meta: dict[str, dict] = {}
    for oid, rec in orders.items():
        state_map[oid] = {
            "state": rec["state"],
            "amount": int(rec["amount"]),
            "paid": int(rec["paid"]),
            "refunded": int(rec["refunded"]),
            "version": int(rec["version"]),
        }
        meta[oid] = {"pending_refund": 0, "prev_state": rec["state"]}

    seen_cmds: set[str] = set()
    results: list[dict] = []

    for cmd in commands:
        cmd_id = cmd["cmd_id"]
        oid = cmd["order_id"]
        event = cmd["event"]
        payload = cmd.get("payload") or {}
        exp_ver = cmd.get("expected_version")

        if cmd_id in seen_cmds:
            od = state_map.get(oid)
            results.append({
                "cmd_id": cmd_id,
                "status": "IDEMPOTENT_HIT",
                "state": od["state"] if od else None,
                "version": od["version"] if od else None,
            })
            continue
        seen_cmds.add(cmd_id)

        od = state_map.get(oid)
        if od is None:
            results.append({"cmd_id": cmd_id, "status": "NOT_FOUND", "state": None, "version": None})
            continue

        if exp_ver is not None and exp_ver != od["version"]:
            results.append({"cmd_id": cmd_id, "status": "CONFLICT", "state": od["state"], "version": od["version"]})
            continue

        st = od["state"]
        status = "OK"

        if event == "PAY":
            if st != "CREATED":
                status = "INVALID_TRANSITION"
            else:
                p_amt = payload.get("amount", 0)
                if not isinstance(p_amt, int) or isinstance(p_amt, bool) or p_amt <= 0:
                    status = "GUARD_FAILED"
                else:
                    od["paid"] += p_amt
                    od["version"] += 1
                    if od["paid"] >= od["amount"]:
                        od["state"] = "PAID"
                        status = "OK"
                    else:
                        status = "PARTIAL_PAY"
        elif event == "CANCEL":
            if st != "CREATED":
                status = "INVALID_TRANSITION"
            elif od["paid"] != 0:
                status = "GUARD_FAILED"
            else:
                od["state"] = "CANCELLED"
                od["version"] += 1
        elif event == "PACK":
            if st != "PAID":
                status = "INVALID_TRANSITION"
            else:
                od["state"] = "PACKED"
                od["version"] += 1
        elif event == "SHIP":
            if st != "PACKED":
                status = "INVALID_TRANSITION"
            else:
                tracking = payload.get("tracking")
                if not isinstance(tracking, str) or not tracking.strip():
                    status = "GUARD_FAILED"
                else:
                    od["state"] = "SHIPPED"
                    od["version"] += 1
        elif event == "DELIVER":
            if st != "SHIPPED":
                status = "INVALID_TRANSITION"
            else:
                od["state"] = "DELIVERED"
                od["version"] += 1
        elif event == "REQUEST_REFUND":
            if st not in ("PAID", "PACKED", "DELIVERED", "PARTIAL_REFUNDED"):
                status = "INVALID_TRANSITION"
            else:
                r_amt = payload.get("amount", 0)
                if not isinstance(r_amt, int) or isinstance(r_amt, bool) or not (0 < r_amt <= od["paid"] - od["refunded"]):
                    status = "GUARD_FAILED"
                else:
                    meta[oid]["prev_state"] = st
                    meta[oid]["pending_refund"] = r_amt
                    od["state"] = "REFUNDING"
                    od["version"] += 1
        elif event == "APPROVE_REFUND":
            if st != "REFUNDING":
                status = "INVALID_TRANSITION"
            else:
                od["refunded"] += meta[oid]["pending_refund"]
                meta[oid]["pending_refund"] = 0
                od["state"] = "REFUNDED" if od["refunded"] >= od["paid"] else "PARTIAL_REFUNDED"
                od["version"] += 1
        elif event == "REJECT_REFUND":
            if st != "REFUNDING":
                status = "INVALID_TRANSITION"
            else:
                meta[oid]["pending_refund"] = 0
                od["state"] = meta[oid]["prev_state"]
                od["version"] += 1
        else:
            status = "INVALID_TRANSITION"

        results.append({
            "cmd_id": cmd_id,
            "status": status,
            "state": od["state"],
            "version": od["version"],
        })

    return {"orders": state_map, "results": results}
