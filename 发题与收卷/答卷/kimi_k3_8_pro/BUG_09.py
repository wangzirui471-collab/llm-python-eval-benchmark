class _ColdChainBinTracker:
    def __init__(self, spec):
        self.cid = str(spec["cid"])
        self.max_weight = float(spec["max_weight"])
        self.max_volume = float(spec["max_volume"])
        self.eff_min = int(spec["min_temp"])
        self.eff_max = int(spec["max_temp"])
        self.freight_cost = float(spec["freight_cost"])
        self.used_weight = 0.0
        self.used_volume = 0.0
        self.packed_items = []
        self.packed_skus = []

    def can_fit(self, item):
        weight = float(item["weight"])
        volume = float(item["volume"])
        item_min = int(item["min_temp"])
        item_max = int(item["max_temp"])
        if weight <= 0 or volume <= 0 or item_min > item_max:
            return False
        if self.used_weight + weight > self.max_weight + 1e-9:
            return False
        if self.used_volume + volume > self.max_volume + 1e-9:
            return False
        return max(self.eff_min, item_min) <= min(self.eff_max, item_max)

    def add_item(self, item):
        weight = float(item["weight"])
        volume = float(item["volume"])
        item_min = int(item["min_temp"])
        item_max = int(item["max_temp"])
        self.used_weight += weight
        self.used_volume += volume
        self.packed_items.append(item)
        self.packed_skus.append(str(item["sku"]))
        self.eff_min = max(self.eff_min, item_min)
        self.eff_max = min(self.eff_max, item_max)


def pack_shipping_containers(items: list[dict], containers: list[dict]) -> dict:
    checked_items = [item for item in (items or []) if isinstance(item, dict) and "sku" in item and "weight" in item and "volume" in item]
    bins = []
    for spec in (containers or []):
        if not isinstance(spec, dict) or "cid" not in spec or "max_weight" not in spec or "max_volume" not in spec:
            continue
        if int(spec["min_temp"]) <= int(spec["max_temp"]):
            bins.append(_ColdChainBinTracker(spec))
    ordered = sorted(checked_items, key=lambda item: (-float(item["weight"]), -float(item["volume"]), str(item["sku"])))
    unassigned = []
    for item in ordered:
        for tracker in bins:
            if tracker.can_fit(item):
                tracker.add_item(item)
                break
        else:
            unassigned.append(str(item["sku"]))
    allocations = []
    loads = {}
    total_freight = 0.0
    for tracker in bins:
        if tracker.packed_items:
            total_freight += tracker.freight_cost
            running = 0.0
            for index, item in enumerate(tracker.packed_items):
                if index == len(tracker.packed_items) - 1:
                    share = round(tracker.freight_cost - running, 4)
                else:
                    share = round(tracker.freight_cost * float(item["weight"]) / tracker.used_weight, 4)
                    running += share
                allocations.append({"sku": str(item["sku"]), "cid": tracker.cid, "allocated_freight": share})
        loads[tracker.cid] = {
            "skus": list(tracker.packed_skus),
            "used_weight": round(tracker.used_weight, 4),
            "used_volume": round(tracker.used_volume, 4),
            "effective_temp_range": (tracker.eff_min, tracker.eff_max),
        }
    allocations.sort(key=lambda record: record["sku"])
    return {
        "assignments": allocations,
        "unassigned": sorted(unassigned),
        "container_loads": loads,
        "total_freight": round(total_freight, 4),
    }
