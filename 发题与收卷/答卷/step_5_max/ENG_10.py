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


def compact_wal_segments(segments: list[bytes], base_snapshot: dict[str, str] | None = None) -> dict:
    state = dict(base_snapshot or {})
    max_lsn = 0
    valid_records = 0
    truncated = []
    dropped = 0
    for segment_index, segment in enumerate(segments):
        offset = 0
        while offset < len(segment):
            try:
                if offset + 17 > len(segment):
                    raise ValueError("short header")
                magic = segment[offset:offset + 2]
                lsn, op_type, key_len, val_len = struct.unpack_from(">QBHI", segment, offset + 2)
                if magic != b"WL" or lsn == 0 or op_type not in (1, 2) or key_len == 0:
                    raise ValueError("invalid header")
                if op_type == 2 and val_len != 0:
                    raise ValueError("delete has value")
                total = 17 + key_len + val_len + 4
                if offset + total > len(segment):
                    raise ValueError("short frame")
                body = segment[offset + 2:offset + total - 4]
                checksum = struct.unpack_from(">I", segment, offset + total - 4)[0]
                if zlib.crc32(body) & 0xFFFFFFFF != checksum:
                    raise ValueError("checksum")
                key_start = offset + 17
                key = segment[key_start:key_start + key_len].decode("utf-8")
                value = segment[key_start + key_len:key_start + key_len + val_len].decode("utf-8")
            except (ValueError, UnicodeDecodeError, struct.error):
                truncated.append(segment_index)
                dropped += len(segment) - offset
                break
            offset += total
            if lsn <= max_lsn:
                continue
            max_lsn = lsn
            valid_records += 1
            if op_type == 1:
                state[key] = value
            else:
                state.pop(key, None)
    compacted = []
    for new_lsn, key in enumerate(sorted(state, key=lambda item: item.encode("utf-8")), 1):
        key_bytes = key.encode("utf-8")
        value_bytes = state[key].encode("utf-8")
        body = struct.pack(">QBHI", new_lsn, 1, len(key_bytes), len(value_bytes)) + key_bytes + value_bytes
        compacted.append(b"WL" + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF))
    return {"state": state, "max_valid_lsn": max_lsn, "valid_records": valid_records,
            "truncated_segments": truncated, "dropped_bytes": dropped,
            "compacted_wal": b"".join(compacted)}
