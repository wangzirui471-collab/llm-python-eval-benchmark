import struct


def _crc8_atm(buf: bytes) -> int:
    crc = 0
    for b in buf:
        crc ^= b
        for _ in range(8):
            if crc & 0x80:
                crc = ((crc << 1) ^ 0x07) & 0xFF
            else:
                crc = (crc << 1) & 0xFF
    return crc


def decode_telemetry_frames(data: bytes) -> list[dict]:
    if not data:
        return []
    frames: list[dict] = []
    off = 0
    n = len(data)

    while off < n:
        if off + 3 > n:
            raise ValueError("Truncated frame header")
        (hdr,) = struct.unpack_from(">H", data, off)
        sig = (hdr >> 12) & 0xF
        if sig != 0xA:
            raise ValueError("Invalid frame signature")
        channel = (hdr >> 9) & 0x7
        count = (hdr >> 4) & 0x1F
        flags = hdr & 0xF
        if flags & 0b1100:
            raise ValueError("Invalid flags")

        width = 8 if channel <= 2 else (12 if channel <= 5 else 16)
        total_bits = count * width
        payload_bytes = (total_bits + 7) // 8
        frame_end = off + 2 + payload_bytes + 1
        if frame_end > n:
            raise ValueError("Truncated frame payload or CRC")

        frame_body = data[off : off + 2 + payload_bytes]
        crc_byte = data[off + 2 + payload_bytes]
        if _crc8_atm(frame_body) != crc_byte:
            raise ValueError("CRC mismatch")

        payload = data[off + 2 : off + 2 + payload_bytes]
        bits_val = int.from_bytes(payload, "big") if payload_bytes else 0
        pad_bits = payload_bytes * 8 - total_bits
        if pad_bits and (bits_val & ((1 << pad_bits) - 1)) != 0:
            raise ValueError("Non-zero padding bits")

        signed = bool(flags & 0x2)
        diff_mode = bool(flags & 0x1)
        sign_bit = 1 << (width - 1)
        mask = (1 << width) - 1

        values: list[int] = []
        for idx in range(count):
            shift = pad_bits + (count - 1 - idx) * width
            v = (bits_val >> shift) & mask
            if signed and (v & sign_bit):
                v -= 1 << width
            if diff_mode and idx > 0:
                v = values[-1] + v
            values.append(v)

        frames.append({"channel": channel, "values": values})
        off = frame_end

    return frames
