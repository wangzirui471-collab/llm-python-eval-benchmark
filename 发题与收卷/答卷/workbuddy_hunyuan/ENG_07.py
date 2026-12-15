import csv
import io


def _parse(text: str, key_cols: list[str]):
    rows = list(csv.reader(io.StringIO(text)))
    if not rows:
        return [], {}
    header = rows[0]
    idx = {c: i for i, c in enumerate(header)}
    data = {}
    for row in rows[1:]:
        if not row:
            continue
        rec = {c: (row[idx[c]] if idx[c] < len(row) else "") for c in header}
        pk = tuple(rec.get(c, "") for c in key_cols)
        data[pk] = rec
    return header, data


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
    non_keys = [c for c in header if c not in key_cols]
    conflicts = []
    stats = {"inserted": 0, "deleted": 0, "updated": 0, "conflict_count": 0}
    final_rows: dict[tuple, dict] = {}

    def choose(a, b):
        if conflict_policy == "left_wins":
            return a
        if conflict_policy == "right_wins":
            return b
        return a

    all_keys = sorted(set(base) | set(left) | set(right), key=lambda k: str(k))
    for pk in all_keys:
        b, l, r = base.get(pk), left.get(pk), right.get(pk)
        if b is not None:
            if l is None and r is None:
                stats["deleted"] += 1
                continue
            if l is None or r is None:
                other = r if l is None else l
                if other == b:
                    stats["deleted"] += 1
                    continue
                conflicts.append({"key": pk, "cols": ["__ROW_DELETE__"]})
                stats["conflict_count"] += 1
                if conflict_policy == "left_wins":
                    if l is not None:
                        final_rows[pk] = dict(l)
                elif conflict_policy == "right_wins":
                    if r is not None:
                        final_rows[pk] = dict(r)
                else:
                    final_rows[pk] = dict(other)
                continue
            if l == b and r == b:
                final_rows[pk] = dict(b)
                continue
            if l == r:
                final_rows[pk] = dict(l)
                stats["updated"] += 1
                continue
            merged = dict(b)
            bad = []
            for c in non_keys:
                lv, rv, bv = l[c], r[c], b[c]
                if lv == bv:
                    merged[c] = rv
                elif rv == bv:
                    merged[c] = lv
                elif lv == rv:
                    merged[c] = lv
                else:
                    bad.append(c)
                    merged[c] = choose(lv, rv)
            if bad:
                conflicts.append({"key": pk, "cols": sorted(bad)})
                stats["conflict_count"] += 1
            if merged != b:
                stats["updated"] += 1
            final_rows[pk] = merged
        else:
            if l is None and r is None:
                continue
            if l is None:
                final_rows[pk] = dict(r)
                stats["inserted"] += 1
                continue
            if r is None:
                final_rows[pk] = dict(l)
                stats["inserted"] += 1
                continue
            if l == r:
                final_rows[pk] = dict(l)
                stats["inserted"] += 1
                continue
            bad = [c for c in header if l.get(c) != r.get(c)]
            conflicts.append({"key": pk, "cols": sorted(bad)})
            stats["conflict_count"] += 1
            final_rows[pk] = dict(choose(l, r))
            stats["inserted"] += 1

    if conflict_policy == "fail" and stats["conflict_count"] > 0:
        return {"status": "CONFLICT", "merged_csv": None, "conflicts": conflicts, "stats": stats}

    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(header)
    for pk in sorted(final_rows, key=lambda k: str(k)):
        rec = final_rows[pk]
        writer.writerow([rec.get(c, "") for c in header])
    return {"status": "OK", "merged_csv": buf.getvalue(), "conflicts": conflicts, "stats": stats}
