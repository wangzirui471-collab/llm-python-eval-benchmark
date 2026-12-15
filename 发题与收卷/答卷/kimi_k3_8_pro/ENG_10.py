import struct
import zlib


def compact_wal_segments(segments: list[bytes], base_snapshot: dict[str, str] | None = None) -> dict:
    state = dict(base_snapshot or {})
    max_valid_lsn = 0
    valid_records = 0
    truncated_segments = []
    dropped_bytes = 0
    for segment_index, segment in enumerate(segments):
        offset = 0
        while offset < len(segment):
            if len(segment) - offset < 17 or segment[offset:offset + 2] != b"WL":
                truncated_segments.append(segment_index)
                dropped_bytes += len(segment) - offset
                break
            try:
                lsn, op_type, key_length, value_length = struct.unpack(">QBHI", segment[offset + 2:offset + 17])
                body_end = offset + 17 + key_length + value_length
                frame_end = body_end + 4
                if frame_end > len(segment):
                    raise ValueError("incomplete frame")
                body = segment[offset + 2:body_end]
                expected_crc = struct.unpack(">I", segment[body_end:frame_end])[0]
                if lsn == 0 or op_type not in (1, 2) or key_length == 0:
                    raise ValueError("invalid frame")
                if op_type == 2 and value_length != 0:
                    raise ValueError("invalid delete frame")
                if zlib.crc32(body) & 0xFFFFFFFF != expected_crc:
                    raise ValueError("checksum mismatch")
                key = segment[offset + 17:offset + 17 + key_length].decode("utf-8", errors="strict")
                value = segment[offset + 17 + key_length:body_end].decode("utf-8", errors="strict")
            except (ValueError, UnicodeDecodeError, struct.error):
                truncated_segments.append(segment_index)
                dropped_bytes += len(segment) - offset
                break
            if lsn > max_valid_lsn:
                if op_type == 1:
                    state[key] = value
                else:
                    state.pop(key, None)
                max_valid_lsn = lsn
                valid_records += 1
            offset = frame_end
    compacted = bytearray()
    for new_lsn, key in enumerate(sorted(state, key=lambda item: item.encode("utf-8")), 1):
        value = state[key]
        key_bytes = key.encode("utf-8")
        value_bytes = value.encode("utf-8")
        body = struct.pack(">QBHI", new_lsn, 1, len(key_bytes), len(value_bytes)) + key_bytes + value_bytes
        compacted.extend(b"WL" + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF))
    return {
        "state": state,
        "max_valid_lsn": max_valid_lsn,
        "valid_records": valid_records,
        "truncated_segments": truncated_segments,
        "dropped_bytes": dropped_bytes,
        "compacted_wal": bytes(compacted),
    }
