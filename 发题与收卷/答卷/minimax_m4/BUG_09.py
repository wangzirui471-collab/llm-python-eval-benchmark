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
        self.packed_items = []
        self.packed_skus = []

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
        # 缺陷 1 修复：必须与箱子「当前有效温区交集」比对，而非箱体初始温区或首件温区。
        # 保证同箱内所有物品与箱体的公共温区交集始终非空。
        if max(self.eff_min, imin) > min(self.eff_max, imax):
            return False
        return True

    def add_item(self, item) -> None:
        w = float(item["weight"])
        v = float(item["volume"])
        imin = int(item["min_temp"])
        imax = int(item["max_temp"])
        self.used_weight += w
        self.used_volume += v
        # 缺陷 2 修复：直接保存物品对象本身，杜绝「排序位置索引 vs 原始索引」张冠李戴
        self.packed_items.append(item)
        self.packed_skus.append(str(item["sku"]))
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
        self.alloc_by_sku = {}

    def _prepare_sorted_queue(self):
        indexed = []
        for pos, it in enumerate(self.raw_items):
            indexed.append((pos, it))
        indexed.sort(
            key=lambda pair: (
                -float(pair[1]["weight"]),
                -float(pair[1]["volume"]),
                str(pair[1]["sku"]),
            )
        )
        self.sorted_work = indexed

    def _pack_all(self):
        for _pos, it in self.sorted_work:
            placed = False
            for tracker in self.bins:
                if tracker.can_fit(it):
                    tracker.add_item(it)
                    placed = True
                    break
            if not placed:
                self.unassigned_skus.append(str(it["sku"]))

    def _compute_freight_shares(self):
        for tracker in self.bins:
            if not tracker.packed_items:
                continue
            total_w = tracker.used_weight
            running = 0.0
            count = len(tracker.packed_items)
            for i, item in enumerate(tracker.packed_items):
                sku = str(item["sku"])
                if i == count - 1:
                    share = round(tracker.freight_cost - running, 4)
                else:
                    share = round(
                        tracker.freight_cost * (float(item["weight"]) / total_w), 4
                    )
                    running += share
                self.alloc_by_sku[sku] = (tracker.cid, share)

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
        for sku in sorted(self.alloc_by_sku):
            cid, cost = self.alloc_by_sku[sku]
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


def pack_shipping_containers(items: list, containers: list) -> dict:
    checked_items = _audit_item_payload(items)
    checked_bins = _audit_container_payload(containers)
    planner = _LegacyColdChainPlanner(checked_items, checked_bins)
    return planner.execute()
