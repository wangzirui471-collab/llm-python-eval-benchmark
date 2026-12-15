class _ColdChainBinTracker:
    def __init__(self, spec):
        self.cid = str(spec["cid"])
        self.max_weight = float(spec["max_weight"])
        self.max_volume = float(spec["max_volume"])
        self.base_min_temp = int(spec["min_temp"])
        self.base_max_temp = int(spec["max_temp"])
        self.freight_cost = float(spec["freight_cost"])
        self.used_weight = 0.0
        self.used_volume = 0.0
        self.eff_min = self.base_min_temp
        self.eff_max = self.base_max_temp
        self.packed_indices = []  # ORIGINAL item indices, in loading order
        self.packed_skus = []

    def can_fit(self, item):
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
        # The item must intersect the CURRENT effective temperature window,
        # which is the intersection of the container and every already-packed
        # item -- not merely the container's own range or the first item's.
        if max(self.eff_min, imin) > min(self.eff_max, imax):
            return False
        return True

    def add_item(self, orig_idx, item):
        w = float(item["weight"])
        v = float(item["volume"])
        imin = int(item["min_temp"])
        imax = int(item["max_temp"])
        self.used_weight += w
        self.used_volume += v
        self.packed_indices.append(orig_idx)
        self.packed_skus.append(str(item["sku"]))
        # Narrow the shared temperature window immediately and persistently.
        self.eff_min = max(self.eff_min, imin)
        self.eff_max = min(self.eff_max, imax)


class _LegacyColdChainPlanner:
    def __init__(self, items, containers):
        self.raw_items = list(items or [])
        self.bins = []
        for c in containers or []:
            if int(c["min_temp"]) <= int(c["max_temp"]):
                self.bins.append(_ColdChainBinTracker(c))
        self.sorted_work = []
        self.unassigned_skus = []
        self.alloc_by_pos = {}

    def _prepare_sorted_queue(self):
        indexed = []
        for pos, it in enumerate(self.raw_items):
            indexed.append((pos, it))
        indexed.sort(key=lambda pair: (-float(pair[1]["weight"]), -float(pair[1]["volume"]), str(pair[1]["sku"])))
        self.sorted_work = indexed

    def _pack_all(self):
        for orig_pos, it in self.sorted_work:
            placed = False
            for tracker in self.bins:
                if tracker.can_fit(it):
                    # Store the ORIGINAL index so freight shares bind to the
                    # correct item; using the sorted position mislabels skus.
                    tracker.add_item(orig_pos, it)
                    placed = True
                    break
            if not placed:
                self.unassigned_skus.append(str(it["sku"]))

    def _compute_freight_shares(self):
        for tracker in self.bins:
            if not tracker.packed_indices:
                continue
            total_w = tracker.used_weight
            running = 0.0
            count = len(tracker.packed_indices)
            for i, ref_idx in enumerate(tracker.packed_indices):
                item = self.raw_items[ref_idx]
                if i == count - 1:
                    share = round(tracker.freight_cost - running, 4)
                else:
                    share = round(tracker.freight_cost * (float(item["weight"]) / total_w), 4)
                    running += share
                self.alloc_by_pos[str(item["sku"])] = (tracker.cid, share)

    def _build_loads_report(self):
        loads = {}
        total_freight = 0.0
        for tracker in self.bins:
            if tracker.packed_skus:
                total_freight += tracker.freight_cost
            loads[tracker.cid] = {
                "skus": list(tracker.packed_skus),
                "used_weight": round(tracker.used_weight, 4),
                "used_volume": round(tracker.used_volume, 4),
                "effective_temp_range": (tracker.eff_min, tracker.eff_max),
            }
        return loads, round(total_freight, 4)

    def execute(self):
        self._prepare_sorted_queue()
        self._pack_all()
        self._compute_freight_shares()
        loads, total_freight = self._build_loads_report()
        assignments = []
        for sku in sorted(self.alloc_by_pos):
            cid, cost = self.alloc_by_pos[sku]
            assignments.append({"sku": sku, "cid": cid, "allocated_freight": cost})
        return {
            "assignments": assignments,
            "unassigned": sorted(self.unassigned_skus),
            "container_loads": loads,
            "total_freight": total_freight,
        }


def pack_shipping_containers(items: list[dict], containers: list[dict]) -> dict:
    clean_items = []
    for row in items or []:
        if isinstance(row, dict) and "sku" in row and "weight" in row and "volume" in row:
            clean_items.append(row)
    clean_bins = []
    for row in containers or []:
        if isinstance(row, dict) and "cid" in row and "max_weight" in row and "max_volume" in row:
            clean_bins.append(row)
    return _LegacyColdChainPlanner(clean_items, clean_bins).execute()
