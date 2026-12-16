from collections import deque
from copy import deepcopy
from decimal import Decimal, ROUND_HALF_UP, localcontext
import hashlib
import heapq


def pack_shipping_containers(items: list[dict], containers: list[dict]) -> dict:
    bins = []
    for raw in containers or []:
        minimum, maximum = int(raw["min_temp"]), int(raw["max_temp"])
        if minimum > maximum:
            continue
        bins.append({"cid": str(raw["cid"]), "max_weight": float(raw["max_weight"]),
                     "max_volume": float(raw["max_volume"]), "min": minimum, "max": maximum,
                     "freight": float(raw["freight_cost"]), "weight": 0.0, "volume": 0.0,
                     "items": []})
    work = [(index, item) for index, item in enumerate(items or []) if isinstance(item, dict) and "sku" in item]
    work.sort(key=lambda pair: (-float(pair[1]["weight"]), -float(pair[1]["volume"]), str(pair[1]["sku"])))
    unassigned = []
    for _, item in work:
        weight, volume = float(item["weight"]), float(item["volume"])
        minimum, maximum = int(item["min_temp"]), int(item["max_temp"])
        if weight <= 0 or volume <= 0 or minimum > maximum:
            unassigned.append(str(item["sku"]))
            continue
        for bin_record in bins:
            if bin_record["weight"] + weight > bin_record["max_weight"] + 1e-9:
                continue
            if bin_record["volume"] + volume > bin_record["max_volume"] + 1e-9:
                continue
            new_min, new_max = max(bin_record["min"], minimum), min(bin_record["max"], maximum)
            if new_min > new_max:
                continue
            bin_record["items"].append(item)
            bin_record["weight"] += weight
            bin_record["volume"] += volume
            bin_record["min"], bin_record["max"] = new_min, new_max
            break
        else:
            unassigned.append(str(item["sku"]))
    assignments = []
    loads = {}
    total_freight = 0.0
    for bin_record in bins:
        packed = bin_record["items"]
        if packed:
            total_freight += bin_record["freight"]
            running = 0.0
            for index, item in enumerate(packed):
                if index == len(packed) - 1:
                    share = round(bin_record["freight"] - running, 4)
                else:
                    share = round(bin_record["freight"] * float(item["weight"]) / bin_record["weight"], 4)
                    running += share
                assignments.append({"sku": str(item["sku"]), "cid": bin_record["cid"],
                                    "allocated_freight": share})
        loads[bin_record["cid"]] = {
            "skus": [str(item["sku"]) for item in packed],
            "used_weight": round(bin_record["weight"], 4),
            "used_volume": round(bin_record["volume"], 4),
            "effective_temp_range": (bin_record["min"], bin_record["max"]),
        }
    assignments.sort(key=lambda row: row["sku"])
    return {"assignments": assignments, "unassigned": sorted(unassigned),
            "container_loads": loads, "total_freight": round(total_freight, 4)}
