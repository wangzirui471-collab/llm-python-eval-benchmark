from copy import deepcopy


def run_order_fsm(orders: dict[str, dict], commands: list[dict]) -> dict:
    working = deepcopy(orders)
    metadata = {order_id: {"pending_refund": 0, "refund_origin": None} for order_id in working}
    seen_commands = {}
    results = []

    def snapshot(order_id):
        if order_id not in working:
            return None, None
        order = working[order_id]
        return order["state"], order["version"]

    for command in commands:
        command_id = command["cmd_id"]
        if command_id in seen_commands:
            state, version = snapshot(seen_commands[command_id])
            results.append({"cmd_id": command_id, "status": "IDEMPOTENT_HIT", "state": state, "version": version})
            continue
        order_id = command["order_id"]
        seen_commands[command_id] = order_id
        if order_id not in working:
            results.append({"cmd_id": command_id, "status": "NOT_FOUND", "state": None, "version": None})
            continue
        order = working[order_id]
        if command.get("expected_version") is not None and command["expected_version"] != order["version"]:
            results.append({"cmd_id": command_id, "status": "CONFLICT", "state": order["state"], "version": order["version"]})
            continue
        event = command["event"]
        payload = command.get("payload") or {}
        state = order["state"]
        allowed_states = {
            "PAY": {"CREATED"},
            "CANCEL": {"CREATED"},
            "PACK": {"PAID"},
            "SHIP": {"PACKED"},
            "DELIVER": {"SHIPPED"},
            "REQUEST_REFUND": {"PAID", "PACKED", "DELIVERED", "PARTIAL_REFUNDED"},
            "APPROVE_REFUND": {"REFUNDING"},
            "REJECT_REFUND": {"REFUNDING"},
        }
        if event not in allowed_states or state not in allowed_states[event]:
            status = "INVALID_TRANSITION"
        else:
            status = "OK"
            if event == "PAY":
                amount = payload.get("amount", 0)
                if amount <= 0:
                    status = "GUARD_FAILED"
                else:
                    order["paid"] += amount
                    order["version"] += 1
                    if order["paid"] >= order["amount"]:
                        order["state"] = "PAID"
                    else:
                        status = "PARTIAL_PAY"
            elif event == "CANCEL":
                if order["paid"] != 0:
                    status = "GUARD_FAILED"
                else:
                    order["state"] = "CANCELLED"
                    order["version"] += 1
            elif event == "PACK":
                order["state"] = "PACKED"
                order["version"] += 1
            elif event == "SHIP":
                tracking = payload.get("tracking")
                if not isinstance(tracking, str) or not tracking.strip():
                    status = "GUARD_FAILED"
                else:
                    order["state"] = "SHIPPED"
                    order["version"] += 1
            elif event == "DELIVER":
                order["state"] = "DELIVERED"
                order["version"] += 1
            elif event == "REQUEST_REFUND":
                amount = payload.get("amount", 0)
                if amount <= 0 or amount > order["paid"] - order["refunded"]:
                    status = "GUARD_FAILED"
                else:
                    metadata[order_id]["refund_origin"] = state
                    metadata[order_id]["pending_refund"] = amount
                    order["state"] = "REFUNDING"
                    order["version"] += 1
            elif event == "APPROVE_REFUND":
                order["refunded"] += metadata[order_id]["pending_refund"]
                metadata[order_id]["pending_refund"] = 0
                order["state"] = "REFUNDED" if order["refunded"] >= order["paid"] else "PARTIAL_REFUNDED"
                order["version"] += 1
            elif event == "REJECT_REFUND":
                metadata[order_id]["pending_refund"] = 0
                order["state"] = metadata[order_id]["refund_origin"] or "PAID"
                order["version"] += 1
        results.append({"cmd_id": command_id, "status": status, "state": order["state"], "version": order["version"]})
    output_orders = {
        order_id: {key: order[key] for key in ("state", "amount", "paid", "refunded", "version")}
        for order_id, order in working.items()
    }
    return {"orders": output_orders, "results": results}
