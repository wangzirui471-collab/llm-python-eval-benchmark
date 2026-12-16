import struct
import zlib

_HDR_FMT = ">2sQBHI"
_HDR_SIZE = struct.calcsize(_HDR_FMT)  # 17


def compact_wal_segments(
    segments: list[bytes],
    base_snapshot: dict[str, str] | None = None,
) -> dict:
    state: dict[str, str] = dict(base_snapshot) if base_snapshot else {}
    max_valid_lsn = 0
    valid_records = 0
    truncated_segments: list[int] = []
    dropped_bytes = 0

    for seg_idx, seg in enumerate(segments):
        off = 0
        n = len(seg)
        while off < n:
            if off + _HDR_SIZE + 4 > n:
                truncated_segments.append(seg_idx)
                dropped_bytes += n - off
                break
            magic, lsn, op_type, key_len, val_len = struct.unpack_from(_HDR_FMT, seg, off)
            frame_len = _HDR_SIZE + key_len + val_len + 4
            if (
                magic != b"WL"
                or lsn == 0
                or op_type not in (1, 2)
                or key_len == 0
                or (op_type == 2 and val_len != 0)
                or off + frame_len > n
            ):
                truncated_segments.append(seg_idx)
                dropped_bytes += n - off
                break

            payload_body = seg[off + 2 : off + _HDR_SIZE + key_len + val_len]
            (expected_crc,) = struct.unpack_from(">I", seg, off + _HDR_SIZE + key_len + val_len)
            if (zlib.crc32(payload_body) & 0xFFFFFFFF) != expected_crc:
                truncated_segments.append(seg_idx)
                dropped_bytes += n - off
                break

            k_start = off + _HDR_SIZE
            v_start = k_start + key_len
            try:
                key_str = seg[k_start:v_start].decode("utf-8")
                val_str = seg[v_start : v_start + val_len].decode("utf-8")
            except UnicodeDecodeError:
                truncated_segments.append(seg_idx)
                dropped_bytes += n - off
                break

            if lsn > max_valid_lsn:
                max_valid_lsn = lsn
                valid_records += 1
                if op_type == 1:
                    state[key_str] = val_str
                else:
                    state.pop(key_str, None)

            off += frame_len

    out_chunks: list[bytes] = []
    for new_lsn, k in enumerate(sorted(state.keys(), key=lambda s: s.encode("utf-8")), 1):
        kb = k.encode("utf-8")
        vb = state[k].encode("utf-8")
        body = struct.pack(">QBHI", new_lsn, 1, len(kb), len(vb)) + kb + vb
        crc = zlib.crc32(body) & 0xFFFFFFFF
        out_chunks.append(b"WL" + body + struct.pack(">I", crc))

    return {
        "state": state,
        "max_valid_lsn": max_valid_lsn,
        "valid_records": valid_records,
        "truncated_segments": truncated_segments,
        "dropped_bytes": dropped_bytes,
        "compacted_wal": b"".join(out_chunks),
    }
