from collections import OrderedDict, deque
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import ast
import bisect
import csv
import io
import math
import re
import struct
import zlib


def diff_and_patch_csv_streams(base_csv: str, left_csv: str, right_csv: str,
                               key_cols: list[str], conflict_policy: str = "fail") -> dict:
    def read_csv(text):
        rows = list(csv.reader(io.StringIO(text)))
        header = rows[0] if rows else []
        return header, {tuple(row[header.index(column)] for column in key_cols): row
                        for row in rows[1:]}

    header, base = read_csv(base_csv)
    left_header, left = read_csv(left_csv)
    right_header, right = read_csv(right_csv)
    key_indexes = [header.index(column) for column in key_cols]
    nonkey_indexes = [index for index in range(len(header)) if index not in key_indexes]

    def align(row, source_header):
        if row is None:
            return None
        return [row[source_header.index(column)] for column in header]

    left = {key: align(row, left_header) for key, row in left.items()}
    right = {key: align(row, right_header) for key, row in right.items()}
    conflicts = []
    merged_rows = []
    stats = {"inserted": 0, "deleted": 0, "updated": 0, "conflict_count": 0}

    for key in sorted(set(base) | set(left) | set(right), key=str):
        b, l, r = base.get(key), left.get(key), right.get(key)
        conflict_columns = []
        if b is None:
            if l is None:
                chosen = r
                stats["inserted"] += 1
            elif r is None:
                chosen = l
                stats["inserted"] += 1
            elif l == r:
                chosen = l
                stats["inserted"] += 1
            else:
                conflict_columns = sorted(header[index] for index in nonkey_indexes if l[index] != r[index])
                chosen = l if conflict_policy == "left_wins" else r
                stats["inserted"] += 1
        elif l is None and r is None:
            chosen = None
            stats["deleted"] += 1
        elif l is None or r is None:
            surviving = r if l is None else l
            if surviving == b:
                chosen = None
                stats["deleted"] += 1
            else:
                conflict_columns = ["__ROW_DELETE__"]
                if conflict_policy == "left_wins":
                    chosen = l
                elif conflict_policy == "right_wins":
                    chosen = r
                else:
                    chosen = None
                if chosen is not None:
                    stats["updated"] += 1
                else:
                    stats["deleted"] += 1
        else:
            chosen = list(b)
            for index in nonkey_indexes:
                if l[index] == r[index]:
                    chosen[index] = l[index]
                elif l[index] == b[index]:
                    chosen[index] = r[index]
                elif r[index] == b[index]:
                    chosen[index] = l[index]
                else:
                    conflict_columns.append(header[index])
                    chosen[index] = l[index] if conflict_policy == "left_wins" else r[index]
            if chosen != b:
                stats["updated"] += 1
        if conflict_columns:
            conflicts.append({"key": key, "cols": sorted(conflict_columns)})
        if chosen is not None:
            merged_rows.append(chosen)
    stats["conflict_count"] = len(conflicts)
    if conflict_policy == "fail" and conflicts:
        merged_csv = None
        status = "CONFLICT"
    else:
        buffer = io.StringIO()
        writer = csv.writer(buffer, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(merged_rows)
        merged_csv = buffer.getvalue()
        status = "OK"
    return {"status": status, "merged_csv": merged_csv, "conflicts": conflicts, "stats": stats}
