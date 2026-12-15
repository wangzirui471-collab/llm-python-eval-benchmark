import csv
import io


def _read_csv(text):
    reader = csv.reader(io.StringIO(text))
    try:
        header = next(reader)
    except StopIteration:
        return [], []
    return header, [row for row in reader if row]


def diff_and_patch_csv_streams(base_csv: str, left_csv: str, right_csv: str, key_cols: list[str], conflict_policy: str = "fail") -> dict:
    base_header, base_rows = _read_csv(base_csv)
    left_header, left_rows = _read_csv(left_csv)
    right_header, right_rows = _read_csv(right_csv)

    def index_rows(header, rows):
        positions = {name: index for index, name in enumerate(header)}
        result = {}
        for row in rows:
            key = tuple(row[positions[name]] for name in key_cols)
            result[key] = {name: row[positions[name]] for name in base_header}
        return result

    base = index_rows(base_header, base_rows)
    left = index_rows(left_header, left_rows)
    right = index_rows(right_header, right_rows)
    non_keys = [name for name in base_header if name not in key_cols]
    merged = {}
    conflicts = []
    stats = {"inserted": 0, "deleted": 0, "updated": 0, "conflict_count": 0}
    all_keys = sorted(set(base) | set(left) | set(right))
    for key in all_keys:
        base_row = base.get(key)
        left_row = left.get(key)
        right_row = right.get(key)
        row_conflicts = []
        output_row = None
        if base_row is None:
            if left_row is not None and right_row is not None:
                differences = [name for name in non_keys if left_row[name] != right_row[name]]
                if differences:
                    row_conflicts = differences
                    output_row = dict(left_row if conflict_policy != "right_wins" else right_row)
                else:
                    output_row = dict(left_row)
            elif left_row is not None or right_row is not None:
                output_row = dict(left_row if left_row is not None else right_row)
            if output_row is not None:
                stats["inserted"] += 1
        elif left_row is None and right_row is None:
            stats["deleted"] += 1
        elif left_row is None or right_row is None:
            surviving = right_row if left_row is None else left_row
            if surviving == base_row:
                stats["deleted"] += 1
            else:
                row_conflicts = ["__ROW_DELETE__"]
                if conflict_policy == "left_wins":
                    output_row = dict(left_row) if left_row is not None else None
                elif conflict_policy == "right_wins":
                    output_row = dict(right_row) if right_row is not None else None
                else:
                    output_row = dict(surviving)
                if output_row is None:
                    stats["deleted"] += 1
                elif output_row != base_row:
                    stats["updated"] += 1
        else:
            if left_row == right_row:
                output_row = dict(left_row)
            else:
                output_row = dict(base_row)
                for name in non_keys:
                    base_value = base_row[name]
                    left_value = left_row[name]
                    right_value = right_row[name]
                    if left_value == right_value:
                        output_row[name] = left_value
                    elif left_value == base_value:
                        output_row[name] = right_value
                    elif right_value == base_value:
                        output_row[name] = left_value
                    else:
                        row_conflicts.append(name)
                        if conflict_policy == "right_wins":
                            output_row[name] = right_value
                        else:
                            output_row[name] = left_value
            if output_row != base_row:
                stats["updated"] += 1
        if row_conflicts:
            stats["conflict_count"] += 1
            conflicts.append({"key": key, "cols": sorted(row_conflicts)})
        if output_row is not None:
            merged[key] = output_row
    if conflict_policy == "fail" and conflicts:
        return {"status": "CONFLICT", "merged_csv": None, "conflicts": conflicts, "stats": stats}
    stream = io.StringIO()
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(base_header)
    for key in sorted(merged):
        writer.writerow([merged[key][name] for name in base_header])
    return {"status": "OK", "merged_csv": stream.getvalue(), "conflicts": conflicts, "stats": stats}
