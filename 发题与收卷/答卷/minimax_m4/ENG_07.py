import csv
import io


def _read_csv(text: str):
    rows = list(csv.reader(io.StringIO(text)))
    if not rows:
        return [], []
    return rows[0], rows[1:]


def diff_and_patch_csv_streams(base_csv: str, left_csv: str, right_csv: str,
                               key_cols: list[str], conflict_policy: str = "fail") -> dict:
    b_head, b_rows = _read_csv(base_csv)
    l_head, l_rows = _read_csv(left_csv)
    r_head, r_rows = _read_csv(right_csv)

    b_idx = {c: i for i, c in enumerate(b_head)}
    l_idx = {c: i for i, c in enumerate(l_head)}
    r_idx = {c: i for i, c in enumerate(r_head)}

    cols = b_head

    def to_map(rows, idx):
        out = {}
        for row in rows:
            pk = tuple(row[idx[c]] for c in key_cols)
            out[pk] = {c: row[idx[c]] for c in cols}
        return out

    base = to_map(b_rows, b_idx)
    left = to_map(l_rows, l_idx)
    right = to_map(r_rows, r_idx)

    all_keys = set(base) | set(left) | set(right)

    conflicts = []
    result_rows = {}
    inserted = 0
    deleted = 0
    updated = 0

    def winner():
        return "right" if conflict_policy == "right_wins" else "left"

    for pk in all_keys:
        in_b = pk in base
        in_l = pk in left
        in_r = pk in right
        b_row = base.get(pk)
        l_row = left.get(pk)
        r_row = right.get(pk)

        if in_b and in_l and in_r:
            if l_row == b_row and r_row == b_row:
                result_rows[pk] = dict(b_row)
                continue
            if l_row == r_row:
                result_rows[pk] = dict(l_row)
                updated += 1
                continue
            merged = {}
            bad = []
            for c in cols:
                if c in key_cols:
                    merged[c] = b_row[c]
                    continue
                bv, lv, rv = b_row[c], l_row[c], r_row[c]
                if lv == bv and rv == bv:
                    merged[c] = bv
                elif lv == bv:
                    merged[c] = rv
                elif rv == bv:
                    merged[c] = lv
                elif lv == rv:
                    merged[c] = lv
                else:
                    bad.append(c)
                    merged[c] = rv if winner() == "right" else lv
            if bad:
                conflicts.append({"key": pk, "cols": sorted(bad)})
            result_rows[pk] = merged
            if merged != b_row:
                updated += 1

        elif in_b and (not in_l) and (not in_r):
            deleted += 1

        elif in_b and (in_l != in_r):
            other = l_row if in_l else r_row
            other_side = "left" if in_l else "right"
            if other == b_row:
                deleted += 1
            else:
                conflicts.append({"key": pk, "cols": ["__ROW_DELETE__"]})
                if conflict_policy != "fail":
                    if other_side == winner():
                        result_rows[pk] = dict(other)
                        updated += 1
                    else:
                        deleted += 1

        else:
            if in_l and in_r:
                if l_row == r_row:
                    result_rows[pk] = dict(l_row)
                    inserted += 1
                else:
                    bad = [c for c in cols if l_row[c] != r_row[c]]
                    conflicts.append({"key": pk, "cols": sorted(bad)})
                    chosen = r_row if winner() == "right" else l_row
                    result_rows[pk] = dict(chosen)
                    inserted += 1
            elif in_l or in_r:
                result_rows[pk] = dict(l_row if in_l else r_row)
                inserted += 1

    order = sorted(result_rows.keys(), key=lambda k: str(k))
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(b_head)
    for pk in order:
        w.writerow([result_rows[pk][c] for c in b_head])
    merged_csv = buf.getvalue()

    conflict_count = len(conflicts)
    if conflict_policy == "fail" and conflict_count > 0:
        status = "CONFLICT"
        merged_csv = None
    else:
        status = "OK"

    return {
        "status": status,
        "merged_csv": merged_csv,
        "conflicts": conflicts,
        "stats": {
            "inserted": inserted,
            "deleted": deleted,
            "updated": updated,
            "conflict_count": conflict_count,
        },
    }
