import csv
import io


def _parse(csv_text, key_cols):
    reader = csv.reader(io.StringIO(csv_text))
    rows = list(reader)
    if not rows:
        return [], {}
    header = rows[0]
    idx = {name: i for i, name in enumerate(header)}
    records = {}
    for row in rows[1:]:
        if not row:
            continue
        rec = {name: row[i] if i < len(row) else "" for name, i in idx.items()}
        pk = tuple(rec.get(c, "") for c in key_cols)
        records[pk] = rec
    return header, records


def diff_and_patch_csv_streams(
    base_csv: str,
    left_csv: str,
    right_csv: str,
    key_cols: list[str],
    conflict_policy: str = "fail",
) -> dict:
    header, base = _parse(base_csv, key_cols)
    _, left = _parse(left_csv, key_cols)
    _, right = _parse(right_csv, key_cols)
    data_cols = [c for c in header if c not in key_cols]

    out_rows = {}
    conflicts = []
    inserted = deleted = updated = 0

    def row_equal(a, b):
        return all(a.get(c) == b.get(c) for c in header)

    def row_modified_from_base(side_rec, base_rec):
        return any(side_rec.get(c) != base_rec.get(c) for c in data_cols)

    all_pks = set(base) | set(left) | set(right)

    def resolve_conflict(pk, cols):
        conflicts.append({"key": tuple(pk), "cols": sorted(cols)})
        return conflict_policy

    for pk in all_pks:
        b = base.get(pk)
        l = left.get(pk)
        r = right.get(pk)

        if b is not None and l is not None and r is not None:
            # All three present.
            if row_equal(l, r):
                if not row_equal(l, b):
                    out_rows[pk] = dict(l)
                    updated += 1
                else:
                    out_rows[pk] = dict(b)
                continue
            # cell-by-cell three-way merge
            merged = dict(b)
            conflict_cols = []
            for c in data_cols:
                bv, lv, rv = b.get(c), l.get(c), r.get(c)
                if lv == rv:
                    merged[c] = lv
                elif lv == bv and rv != bv:
                    merged[c] = rv
                elif rv == bv and lv != bv:
                    merged[c] = lv
                else:
                    conflict_cols.append(c)
            if conflict_cols:
                pol = resolve_conflict(pk, conflict_cols)
                for c in conflict_cols:
                    merged[c] = l.get(c) if pol == "left_wins" else r.get(c)
            out_rows[pk] = merged
            if not conflict_cols and not row_equal(merged, b):
                updated += 1

        elif b is not None and l is None and r is None:
            # both deleted
            deleted += 1

        elif b is not None and (l is None) != (r is None):
            # one side deleted
            survivor = r if l is None else l
            if not row_modified_from_base(survivor, b):
                deleted += 1
            else:
                pol = resolve_conflict(pk, ["__ROW_DELETE__"])
                if (pol == "left_wins" and l is not None) or (pol == "right_wins" and r is not None):
                    out_rows[pk] = dict(survivor)
                # else deletion stands

        elif b is None and l is not None and r is not None:
            # both added
            if row_equal(l, r):
                out_rows[pk] = dict(l)
                inserted += 1
            else:
                diff_cols = [c for c in header if l.get(c) != r.get(c)]
                pol = resolve_conflict(pk, diff_cols)
                out_rows[pk] = dict(l if pol == "left_wins" else r)
                inserted += 1

        elif b is None:
            # single-side add
            rec = l if l is not None else r
            out_rows[pk] = dict(rec)
            inserted += 1

    conflict_count = len(conflicts)
    if conflict_policy == "fail" and conflict_count > 0:
        return {
            "status": "CONFLICT",
            "merged_csv": None,
            "conflicts": conflicts,
            "stats": {
                "inserted": inserted, "deleted": deleted,
                "updated": updated, "conflict_count": conflict_count,
            },
        }

    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(header)
    for pk in sorted(out_rows, key=lambda k: tuple(str(x) for x in k)):
        writer.writerow([out_rows[pk].get(c, "") for c in header])
    return {
        "status": "OK",
        "merged_csv": buf.getvalue(),
        "conflicts": conflicts,
        "stats": {
            "inserted": inserted, "deleted": deleted,
            "updated": updated, "conflict_count": conflict_count,
        },
    }
