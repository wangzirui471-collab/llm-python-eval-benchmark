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
        self.packed_items: list[dict] = []
        self.packed_skus: list[str] = []

    def can_fit(self, item) -> bool:
        w = float(item["weight"])
        v = float(item["volume"])
        if w <= 0 or v <= 0:
            return False
        imin = int(item["min_temp"])
        imax = int(item["max_temp"])
        if imin > imax:
            return False
        if self.used_weight + w > self.max_weight + 1e-9:
            return False
        if self.used_volume + v > self.max_volume + 1e-9:
            return False
        return max(self.eff_min, imin) <= min(self.eff_max, imax)

    def add_item(self, item) -> None:
        self.used_weight += float(item["weight"])
        self.used_volume += float(item["volume"])
        self.packed_items.append(item)
        self.packed_skus.append(str(item["sku"]))
        self.eff_min = max(self.eff_min, int(item["min_temp"]))
        self.eff_max = min(self.eff_max, int(item["max_temp"]))


def pack_shipping_containers(items: list[dict], containers: list[dict]) -> dict:
    clean_items = [
        r for r in (items or [])
        if isinstance(r, dict) and "sku" in r and "weight" in r and "volume" in r
    ]
    bins = [
        _ColdChainBinTracker(c)
        for c in (containers or [])
        if isinstance(c, dict) and "cid" in c and "max_weight" in c and "max_volume" in c
        and int(c["min_temp"]) <= int(c["max_temp"])
    ]

    sorted_items = sorted(
        clean_items,
        key=lambda it: (-float(it["weight"]), -float(it["volume"]), str(it["sku"])),
    )

    unassigned: list[str] = []
    for it in sorted_items:
        placed = False
        for b in bins:
            if b.can_fit(it):
                b.add_item(it)
                placed = True
                break
        if not placed:
            unassigned.append(str(it["sku"]))

    alloc_by_sku: dict[str, tuple[str, float]] = {}
    loads: dict[str, dict] = {}
    total_freight = 0.0

    for b in bins:
        if b.packed_items:
            total_freight += b.freight_cost
            total_w = b.used_weight
            running = 0.0
            cnt = len(b.packed_items)
            for i, it in enumerate(b.packed_items):
                if i == cnt - 1:
                    share = round(b.freight_cost - running, 4)
                else:
                    share = round(b.freight_cost * (float(it["weight"]) / total_w), 4)
                    running += share
                alloc_by_sku[str(it["sku"])] = (b.cid, share)
        loads[b.cid] = {
            "skus": list(b.packed_skus),
            "used_weight": round(b.used_weight, 4),
            "used_volume": round(b.used_volume, 4),
            "effective_temp_range": (b.eff_min, b.eff_max),
        }

    assignments = [
        {"sku": sku, "cid": alloc_by_sku[sku][0], "allocated_freight": alloc_by_sku[sku][1]}
        for sku in sorted(alloc_by_sku)
    ]
    return {
        "assignments": assignments,
        "unassigned": sorted(unassigned),
        "container_loads": loads,
        "total_freight": round(total_freight, 4),
    }
