import struct
import zlib


def _pack_put(lsn, key_b, val_b):
    body = struct.pack(">QBHI", lsn, 1, len(key_b), len(val_b)) + key_b + val_b
    crc = zlib.crc32(body) & 0xFFFFFFFF
    return b"WL" + body + struct.pack(">I", crc)


def compact_wal_segments(
    segments: list[bytes],
    base_snapshot: dict[str, str] | None = None,
) -> dict:
    state = dict(base_snapshot) if base_snapshot else {}
    max_valid_lsn = 0
    valid_records = 0
    truncated = []
    dropped = 0

    for seg_idx, seg in enumerate(segments):
        pos = 0
        n = len(seg)
        bad = False
        while pos < n:
            start = pos
            # Need at least magic(2) + fixed header(15) + crc(4) = 21 bytes.
            if pos + 2 + 15 + 4 > n:
                bad = True
                break
            if seg[pos:pos + 2] != b"WL":
                bad = True
                break
            pos += 2
            lsn, op_type, key_len, val_len = struct.unpack(">QBHI", seg[pos:pos + 15])
            pos += 15
            if lsn == 0 or op_type not in (1, 2) or key_len == 0:
                bad = True
                break
            if op_type == 2 and val_len != 0:
                # Non-standard: we still read val_len bytes if present.
                pass
            total_body = key_len + val_len
            if pos + total_body + 4 > n:
                bad = True
                break
            key_bytes = seg[pos:pos + key_len]
            pos += key_len
            val_bytes = seg[pos:pos + val_len]
            pos += val_len
            stored_crc = struct.unpack(">I", seg[pos:pos + 4])[0]
            pos += 4
            payload = struct.pack(">QBHI", lsn, op_type, key_len, val_len) + key_bytes + val_bytes
            if stored_crc != (zlib.crc32(payload) & 0xFFFFFFFF):
                bad = True
                break
            try:
                key = key_bytes.decode("utf-8")
                val = val_bytes.decode("utf-8")
            except UnicodeDecodeError:
                bad = True
                break
            if op_type == 2 and val_len != 0:
                bad = True
                break
            # Valid frame -> replay with LSN dedup.
            if lsn > max_valid_lsn:
                max_valid_lsn = lsn
                valid_records += 1
                if op_type == 1:
                    state[key] = val
                else:
                    state.pop(key, None)
        if bad:
            truncated.append(seg_idx)
            dropped += n - start

    compacted = bytearray()
    for i, key in enumerate(sorted(state, key=lambda k: k.encode("utf-8")), start=1):
        compacted += _pack_put(i, key.encode("utf-8"), state[key].encode("utf-8"))

    return {
        "state": state,
        "max_valid_lsn": max_valid_lsn,
        "valid_records": valid_records,
        "truncated_segments": truncated,
        "dropped_bytes": dropped,
        "compacted_wal": bytes(compacted),
    }
