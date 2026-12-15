import struct
import zlib

_HEADER = struct.Struct(">QBHI")
_FIXED = 2 + _HEADER.size + 4


def _pack_frame(lsn: int, op_type: int, key: str, val: str) -> bytes:
    kb = key.encode("utf-8")
    vb = val.encode("utf-8")
    body = _HEADER.pack(lsn, op_type, len(kb), len(vb)) + kb + vb
    crc = zlib.crc32(body) & 0xFFFFFFFF
    return b"WL" + body + struct.pack(">I", crc)


def compact_wal_segments(segments: list[bytes], base_snapshot: dict[str, str] | None = None) -> dict:
    state = dict(base_snapshot) if base_snapshot else {}
    max_valid_lsn = 0
    valid_records = 0
    truncated_segments: list[int] = []
    dropped_bytes = 0

    for si, seg in enumerate(segments):
        seg = bytes(seg)
        n = len(seg)
        off = 0
        broken = False

        while off < n:
            if off + _FIXED > n:
                broken = True
                break
            if seg[off:off + 2] != b"WL":
                broken = True
                break

            lsn, op_type, key_len, val_len = _HEADER.unpack(seg[off + 2:off + 2 + _HEADER.size])

            if lsn == 0 or op_type not in (1, 2) or key_len == 0:
                broken = True
                break
            if op_type == 2 and val_len != 0:
                broken = True
                break

            body_start = off + 2
            body_end = body_start + _HEADER.size + key_len + val_len
            if body_end + 4 > n:
                broken = True
                break

            body = seg[body_start:body_end]
            crc = struct.unpack(">I", seg[body_end:body_end + 4])[0]
            if crc != (zlib.crc32(body) & 0xFFFFFFFF):
                broken = True
                break

            kb = seg[body_start + _HEADER.size: body_start + _HEADER.size + key_len]
            vb = seg[body_start + _HEADER.size + key_len: body_end]
            try:
                key = kb.decode("utf-8")
                val = vb.decode("utf-8")
            except UnicodeDecodeError:
                broken = True
                break

            if lsn > max_valid_lsn:
                max_valid_lsn = lsn
                valid_records += 1
                if op_type == 1:
                    state[key] = val
                else:
                    state.pop(key, None)

            off = body_end + 4

        if broken:
            truncated_segments.append(si)
            dropped_bytes += n - off

    out = bytearray()
    new_lsn = 1
    for key in sorted(state.keys(), key=lambda k: k.encode("utf-8")):
        out += _pack_frame(new_lsn, 1, key, state[key])
        new_lsn += 1

    return {
        "state": state,
        "max_valid_lsn": max_valid_lsn,
        "valid_records": valid_records,
        "truncated_segments": truncated_segments,
        "dropped_bytes": dropped_bytes,
        "compacted_wal": bytes(out),
    }
