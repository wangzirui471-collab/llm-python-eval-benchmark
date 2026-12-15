import copy


def run_order_fsm(orders: dict[str, dict], commands: list[dict]) -> dict:
    state = {
        oid: {
            "state": o["state"],
            "amount": o["amount"],
            "paid": o["paid"],
            "refunded": o["refunded"],
            "version": o["version"],
        }
        for oid, o in orders.items()
    }
    # Per-order auxiliary data for in-flight refund requests (not part of output).
    pending = {}  # oid -> {"amount": int, "base_state": str}
    seen = {}     # cmd_id -> {"state":..., "version":...} snapshot at first completion
    results = []

    def snapshot(oid):
        if oid is None:
            return None, None
        o = state[oid]
        return o["state"], o["version"]

    for cmd in commands:
        cid = cmd.get("cmd_id")
        if cid in seen:
            oid = cmd.get("order_id")
            st, ver = snapshot(oid if oid in state else None)
            results.append({"cmd_id": cid, "status": "IDEMPOTENT_HIT", "state": st, "version": ver})
            continue

        oid = cmd.get("order_id")
        if oid not in state:
            results.append({"cmd_id": cid, "status": "NOT_FOUND", "state": None, "version": None})
            seen[cid] = True
            continue
        o = state[oid]
        exp = cmd.get("expected_version")
        if exp is not None and exp != o["version"]:
            results.append({"cmd_id": cid, "status": "CONFLICT", "state": o["state"], "version": o["version"]})
            seen[cid] = True
            continue

        event = cmd.get("event")
        payload = cmd.get("payload") or {}
        cur = o["state"]
        status = None

        if event == "PAY":
            if cur != "CREATED":
                status = "INVALID_TRANSITION"
            else:
                p_amt = payload.get("amount", 0)
                if not isinstance(p_amt, int) or isinstance(p_amt, bool) or p_amt <= 0:
                    status = "GUARD_FAILED"
                else:
                    o["paid"] += p_amt
                    o["version"] += 1
                    if o["paid"] >= o["amount"]:
                        o["state"] = "PAID"
                        status = "OK"
                    else:
                        status = "PARTIAL_PAY"

        elif event == "CANCEL":
            if cur != "CREATED":
                status = "INVALID_TRANSITION"
            elif o["paid"] != 0:
                status = "GUARD_FAILED"
            else:
                o["state"] = "CANCELLED"
                o["version"] += 1
                status = "OK"

        elif event == "PACK":
            if cur != "PAID":
                status = "INVALID_TRANSITION"
            else:
                o["state"] = "PACKED"
                o["version"] += 1
                status = "OK"

        elif event == "SHIP":
            if cur != "PACKED":
                status = "INVALID_TRANSITION"
            else:
                tracking = payload.get("tracking")
                if not isinstance(tracking, str) or not tracking.strip():
                    status = "GUARD_FAILED"
                else:
                    o["state"] = "SHIPPED"
                    o["version"] += 1
                    status = "OK"

        elif event == "DELIVER":
            if cur != "SHIPPED":
                status = "INVALID_TRANSITION"
            else:
                o["state"] = "DELIVERED"
                o["version"] += 1
                status = "OK"

        elif event == "REQUEST_REFUND":
            if cur not in ("PAID", "PACKED", "DELIVERED", "PARTIAL_REFUNDED"):
                status = "INVALID_TRANSITION"
            else:
                r_amt = payload.get("amount", 0)
                if not isinstance(r_amt, int) or isinstance(r_amt, bool) or not (0 < r_amt <= o["paid"] - o["refunded"]):
                    status = "GUARD_FAILED"
                else:
                    pending[oid] = {"amount": r_amt, "base_state": cur}
                    o["state"] = "REFUNDING"
                    o["version"] += 1
                    status = "OK"

        elif event == "APPROVE_REFUND":
            if cur != "REFUNDING":
                status = "INVALID_TRANSITION"
            else:
                info = pending.pop(oid, {"amount": 0, "base_state": cur})
                o["refunded"] += info["amount"]
                o["version"] += 1
                o["state"] = "REFUNDED" if o["refunded"] >= o["paid"] else "PARTIAL_REFUNDED"
                status = "OK"

        elif event == "REJECT_REFUND":
            if cur != "REFUNDING":
                status = "INVALID_TRANSITION"
            else:
                info = pending.pop(oid, {"amount": 0, "base_state": cur})
                o["state"] = info["base_state"]
                o["version"] += 1
                status = "OK"

        else:
            status = "INVALID_TRANSITION"

        st, ver = snapshot(oid)
        results.append({"cmd_id": cid, "status": status, "state": st, "version": ver})
        seen[cid] = True

    return {"orders": state, "results": results}
