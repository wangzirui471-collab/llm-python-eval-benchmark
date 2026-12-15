def _crc8(buf: bytes) -> int:
    c = 0
    for byte in buf:
        c ^= byte
        for _ in range(8):
            if c & 0x80:
                c = ((c << 1) ^ 0x07) & 0xFF
            else:
                c = (c << 1) & 0xFF
    return c


def decode_telemetry_frames(data: bytes) -> list[dict]:
    out = []
    pos = 0
    n = len(data)
    while pos < n:
        if n - pos < 2:
            raise ValueError("truncated header")
        h = int.from_bytes(data[pos:pos + 2], "big")
        if (h >> 12) != 0xA:
            raise ValueError("bad signature")
        channel = (h >> 9) & 0x7
        count = (h >> 4) & 0x1F
        flags = h & 0xF
        if flags & 0b1100:
            raise ValueError("reserved flags set")
        width = 8 if channel <= 2 else (12 if channel <= 5 else 16)
        nbits = count * width
        nbytes = (nbits + 7) // 8
        frame_len = 2 + nbytes + 1
        if n - pos < frame_len:
            raise ValueError("truncated frame")
        body = data[pos:pos + 2 + nbytes]
        payload = data[pos + 2:pos + 2 + nbytes]
        crc = data[pos + 2 + nbytes]
        if _crc8(body) != crc:
            raise ValueError("crc mismatch")
        pad = nbytes * 8 - nbits
        if pad and payload and (payload[-1] & ((1 << pad) - 1)):
            raise ValueError("nonzero padding")
        raw = int.from_bytes(payload, "big") if payload else 0
        total_bits = nbytes * 8
        mask = (1 << width) - 1
        vals = []
        for i in range(count):
            v = (raw >> (total_bits - (i + 1) * width)) & mask
            if (flags & 0x2) and (v >> (width - 1)):
                v -= (1 << width)
            vals.append(v)
        if flags & 0x1:
            acc = vals[0] if vals else 0
            res = []
            if vals:
                res.append(acc)
                for d in vals[1:]:
                    acc += d
                    res.append(acc)
            vals = res
        out.append({"channel": channel, "values": vals})
        pos += frame_len
    return out
