def encode_bfloat16_stream(raw: bytes, mode: str = "rne") -> bytes:
    if mode not in ("rne", "rtz"):
        raise ValueError("unsupported rounding mode")
    if len(raw) % 4 != 0:
        raise ValueError("input length must be a multiple of 4")
    if not raw:
        return b""
    out = bytearray()
    for i in range(0, len(raw), 4):
        u = int.from_bytes(raw[i:i + 4], "big")
        exp = u & 0x7F800000
        frac = u & 0x007FFFFF
        if exp == 0x7F800000 and frac != 0:
            hi = 0x7FC0
        elif u in (0x7F800000, 0xFF800000, 0, 0x80000000):
            hi = u >> 16
        elif mode == "rtz":
            hi = u >> 16
        else:
            hi = u >> 16
            lo = u & 0xFFFF
            if lo > 0x8000 or (lo == 0x8000 and (hi & 1)):
                hi += 1
            if (hi & 0x7FFF) > 0x7F7F:
                hi = 0x7F80 if not (hi & 0x8000) else 0xFF80
        out += hi.to_bytes(2, "big")
    return bytes(out)
