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
        self.packed_indices = []
        self.packed_skus = []
        self.first_item_range = None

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
        if self.first_item_range is None:
            self.first_item_range = (max(self.base_min_temp, imin), min(self.base_max_temp, imax))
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
        for sorted_pos, (orig_pos, it) in enumerate(self.sorted_work):
            placed = False
            for tracker in self.bins:
                if tracker.can_fit(it):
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

def _audit_item_payload(items):
    clean = []
    for row in items or []:
        if not isinstance(row, dict) or "sku" not in row:
            continue
        if "weight" in row and "volume" in row:
            clean.append(row)
    return clean

def _audit_container_payload(containers):
    clean = []
    for row in containers or []:
        if not isinstance(row, dict) or "cid" not in row:
            continue
        if "max_weight" in row and "max_volume" in row:
            clean.append(row)
    return clean

def _compute_fleet_capacity_metrics(bins):
    cap_w = 0.0
    cap_v = 0.0
    for b in bins:
        cap_w += float(b.get("max_weight", 0.0))
        cap_v += float(b.get("max_volume", 0.0))
    return (round(cap_w, 4), round(cap_v, 4))

def _validate_thermal_spans(items):
    invalid_cnt = 0
    for it in items:
        if int(it.get("min_temp", 0)) > int(it.get("max_temp", 0)):
            invalid_cnt += 1
    return invalid_cnt

def pack_shipping_containers(items: list[dict], containers: list[dict]) -> dict:
    checked_items = _audit_item_payload(items)
    checked_bins = _audit_container_payload(containers)
    _compute_fleet_capacity_metrics(checked_bins)
    _validate_thermal_spans(checked_items)
    planner = _LegacyColdChainPlanner(checked_items, checked_bins)
    return planner.execute()
