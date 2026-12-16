from collections import OrderedDict, deque
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import ast
import bisect
import csv
import io
import math
import re
import struct
import zlib


def run_order_fsm(orders: dict[str, dict], commands: list[dict]) -> dict:
    state = {order_id: {"state": row["state"], "amount": int(row["amount"]),
                        "paid": int(row["paid"]), "refunded": int(row["refunded"]),
                        "version": int(row["version"])}
             for order_id, row in orders.items()}
    internals = {order_id: {"pending": 0, "return_state": None} for order_id in state}
    results = []
    processed = {}

    def snapshot(order_id):
        row = state.get(order_id)
        return {"state": None if row is None else row["state"],
                "version": None if row is None else row["version"]}

    for command in commands:
        command_id = command.get("cmd_id")
        order_id = command.get("order_id")
        if command_id in processed:
            current = snapshot(order_id)
            results.append({"cmd_id": command_id, "status": "IDEMPOTENT_HIT", **current})
            continue
        row = state.get(order_id)
        status = "NOT_FOUND"
        if row is not None:
            expected = command.get("expected_version")
            if expected is not None and expected != row["version"]:
                status = "CONFLICT"
            else:
                event = command.get("event")
                payload = command.get("payload") or {}
                current_state = row["state"]
                extra = internals[order_id]
                if event == "PAY":
                    amount = payload.get("amount", 0)
                    if current_state != "CREATED":
                        status = "INVALID_TRANSITION"
                    elif amount <= 0:
                        status = "GUARD_FAILED"
                    else:
                        row["paid"] += amount
                        row["version"] += 1
                        if row["paid"] >= row["amount"]:
                            row["state"] = "PAID"
                            status = "OK"
                        else:
                            status = "PARTIAL_PAY"
                elif event == "CANCEL":
                    if current_state != "CREATED":
                        status = "INVALID_TRANSITION"
                    elif row["paid"] != 0:
                        status = "GUARD_FAILED"
                    else:
                        row["state"] = "CANCELLED"
                        row["version"] += 1
                        status = "OK"
                elif event == "PACK":
                    if current_state != "PAID":
                        status = "INVALID_TRANSITION"
                    else:
                        row["state"] = "PACKED"
                        row["version"] += 1
                        status = "OK"
                elif event == "SHIP":
                    if current_state != "PACKED":
                        status = "INVALID_TRANSITION"
                    elif not isinstance(payload.get("tracking"), str) or not payload["tracking"].strip():
                        status = "GUARD_FAILED"
                    else:
                        row["state"] = "SHIPPED"
                        row["version"] += 1
                        status = "OK"
                elif event == "DELIVER":
                    if current_state != "SHIPPED":
                        status = "INVALID_TRANSITION"
                    else:
                        row["state"] = "DELIVERED"
                        row["version"] += 1
                        status = "OK"
                elif event == "REQUEST_REFUND":
                    amount = payload.get("amount", 0)
                    if current_state not in ("PAID", "PACKED", "DELIVERED", "PARTIAL_REFUNDED"):
                        status = "INVALID_TRANSITION"
                    elif not (0 < amount <= row["paid"] - row["refunded"]):
                        status = "GUARD_FAILED"
                    else:
                        extra["return_state"] = current_state
                        extra["pending"] = amount
                        row["state"] = "REFUNDING"
                        row["version"] += 1
                        status = "OK"
                elif event == "APPROVE_REFUND":
                    if current_state != "REFUNDING":
                        status = "INVALID_TRANSITION"
                    else:
                        row["refunded"] += extra["pending"]
                        extra["pending"] = 0
                        row["state"] = "REFUNDED" if row["refunded"] >= row["paid"] else "PARTIAL_REFUNDED"
                        row["version"] += 1
                        status = "OK"
                elif event == "REJECT_REFUND":
                    if current_state != "REFUNDING":
                        status = "INVALID_TRANSITION"
                    else:
                        extra["pending"] = 0
                        row["state"] = extra["return_state"]
                        row["version"] += 1
                        status = "OK"
                else:
                    status = "INVALID_TRANSITION"
        processed[command_id] = status
        results.append({"cmd_id": command_id, "status": status, **snapshot(order_id)})
    return {"orders": state, "results": results}
