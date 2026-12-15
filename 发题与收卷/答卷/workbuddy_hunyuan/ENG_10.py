import struct
import zlib


def _frame(lsn: int, op: int, key: str, val: str) -> bytes:
    kb = key.encode("utf-8")
    vb = val.encode("utf-8")
    body = struct.pack(">QBHI", lsn, op, len(kb), len(vb)) + kb + vb
    return b"WL" + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)


def compact_wal_segments(segments: list[bytes], base_snapshot: dict[str, str] | None = None) -> dict:
    state = dict(base_snapshot or {})
    max_valid_lsn = 0
    valid_records = 0
    truncated_segments = []
    dropped_bytes = 0

    for si, seg in enumerate(segments):
        pos = 0
        n = len(seg)
        while pos < n:
            start = pos
            bad = True
            if n - pos >= 17:
                magic, lsn, op, kl, vl = struct.unpack_from(">2sQBHI", seg, pos)
                body_len = 15 + kl + vl
                total = 17 + kl + vl + 4
                if n - pos >= total and magic == b"WL":
                    body = seg[pos + 2:pos + 2 + body_len]
                    crc = struct.unpack_from(">I", seg, pos + 2 + body_len)[0]
                    if (lsn > 0 and op in (1, 2) and kl > 0
                            and not (op == 2 and vl != 0)
                            and crc == (zlib.crc32(body) & 0xFFFFFFFF)):
                        try:
                            key = body[15:15 + kl].decode("utf-8")
                            val = body[15 + kl:15 + kl + vl].decode("utf-8")
                        except UnicodeDecodeError:
                            key = None
                        if key is not None:
                            bad = False
                            pos = start + total
                            if lsn > max_valid_lsn:
                                max_valid_lsn = lsn
                                valid_records += 1
                                if op == 1:
                                    state[key] = val
                                else:
                                    state.pop(key, None)
            if bad:
                truncated_segments.append(si)
                dropped_bytes += n - start
                break

    out = b""
    for i, key in enumerate(sorted(state), 1):
        out += _frame(i, 1, key, state[key])
    return {
        "state": state,
        "max_valid_lsn": max_valid_lsn,
        "valid_records": valid_records,
        "truncated_segments": truncated_segments,
        "dropped_bytes": dropped_bytes,
        "compacted_wal": out,
    }
