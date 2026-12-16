import csv
import io


def _parse_csv(text: str, key_cols: list[str]) -> tuple[list[str], dict[tuple, dict[str, str]]]:
    reader = csv.reader(io.StringIO(text))
    rows = list(reader)
    if not rows:
        return [], {}
    header = rows[0]
    data: dict[tuple, dict[str, str]] = {}
    for r in rows[1:]:
        if not r:
            continue
        rec = {header[i]: r[i] for i in range(len(header))}
        pk = tuple(rec[k] for k in key_cols)
        data[pk] = rec
    return header, data


def diff_and_patch_csv_streams(
    base_csv: str,
    left_csv: str,
    right_csv: str,
    key_cols: list[str],
    conflict_policy: str = "fail",
) -> dict:
    base_header, base_map = _parse_csv(base_csv, key_cols)
    _, left_map = _parse_csv(left_csv, key_cols)
    _, right_map = _parse_csv(right_csv, key_cols)

    all_pks = sorted(set(base_map) | set(left_map) | set(right_map))
    merged_rows: dict[tuple, dict[str, str]] = {}
    conflicts: list[dict] = []
    inserted = deleted = updated = 0

    for pk in all_pks:
        b = base_map.get(pk)
        l = left_map.get(pk)
        r = right_map.get(pk)

        if b is not None:
            if l is None and r is None:
                deleted += 1
            elif l is None:
                if r == b:
                    deleted += 1
                else:
                    conflicts.append({"key": pk, "cols": ["__ROW_DELETE__"]})
                    if conflict_policy == "left_wins":
                        deleted += 1
                    elif conflict_policy == "right_wins":
                        merged_rows[pk] = dict(r)
                        updated += 1
            elif r is None:
                if l == b:
                    deleted += 1
                else:
                    conflicts.append({"key": pk, "cols": ["__ROW_DELETE__"]})
                    if conflict_policy == "right_wins":
                        deleted += 1
                    elif conflict_policy == "left_wins":
                        merged_rows[pk] = dict(l)
                        updated += 1
            else:
                if l == b and r == b:
                    merged_rows[pk] = dict(b)
                elif l == r:
                    merged_rows[pk] = dict(l)
                    updated += 1
                else:
                    row_out = {}
                    c_cols = []
                    for col in base_header:
                        bv, lv, rv = b[col], l[col], r[col]
                        if lv == rv:
                            row_out[col] = lv
                        elif lv == bv:
                            row_out[col] = rv
                        elif rv == bv:
                            row_out[col] = lv
                        else:
                            c_cols.append(col)
                            row_out[col] = lv if conflict_policy == "left_wins" else rv
                    if c_cols:
                        conflicts.append({"key": pk, "cols": sorted(c_cols)})
                    merged_rows[pk] = row_out
                    updated += 1
        else:
            if l is not None and r is None:
                merged_rows[pk] = dict(l)
                inserted += 1
            elif r is not None and l is None:
                merged_rows[pk] = dict(r)
                inserted += 1
            else:
                c_cols = [col for col in base_header if l[col] != r[col]]
                if c_cols:
                    conflicts.append({"key": pk, "cols": sorted(c_cols)})
                merged_rows[pk] = dict(l) if conflict_policy == "left_wins" else dict(r)
                inserted += 1

    stats = {
        "inserted": inserted,
        "deleted": deleted,
        "updated": updated,
        "conflict_count": len(conflicts),
    }

    if conflict_policy == "fail" and conflicts:
        return {"status": "CONFLICT", "merged_csv": None, "conflicts": conflicts, "stats": stats}

    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(base_header)
    for pk in sorted(merged_rows):
        rec = merged_rows[pk]
        writer.writerow([rec[col] for col in base_header])

    return {"status": "OK", "merged_csv": buf.getvalue(), "conflicts": conflicts, "stats": stats}
