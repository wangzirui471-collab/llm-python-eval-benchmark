def encode_bfloat16_stream(raw: bytes, mode: str = "rne") -> bytes:
    if mode not in ("rne", "rtz"):
        raise ValueError("unsupported mode")
    if len(raw) % 4 != 0:
        raise ValueError("raw length must be a multiple of 4")
    if not raw:
        return b""

    out = bytearray()
    for i in range(0, len(raw), 4):
        u = (raw[i] << 24) | (raw[i + 1] << 16) | (raw[i + 2] << 8) | raw[i + 3]
        sign = (u >> 31) & 0x1
        exp = (u >> 23) & 0xFF
        mant = u & 0x7FFFFF

        # NaN: exponent all ones and nonzero mantissa -> canonical 0x7FC0
        if exp == 0xFF and mant != 0:
            out.extend((0x7FC0).to_bytes(2, "big"))
            continue
        # Infinity
        if exp == 0xFF and mant == 0:
            val = 0x7F80 if sign == 0 else 0xFF80
            out.extend(val.to_bytes(2, "big"))
            continue
        # Zero
        if u & 0x7FFFFFFF == 0:
            val = 0x0000 if sign == 0 else 0x8000
            out.extend(val.to_bytes(2, "big"))
            continue

        hi = u >> 16
        if mode == "rtz":
            out.extend((hi & 0xFFFF).to_bytes(2, "big"))
            continue

        lo = u & 0xFFFF
        if lo > 0x8000 or (lo == 0x8000 and (hi & 1)):
            hi += 1
        hi &= 0xFFFF
        abs_hi = hi & 0x7FFF
        if abs_hi > 0x7F7F:
            hi = 0x7F80 if sign == 0 else 0xFF80
        out.extend(hi.to_bytes(2, "big"))
    return bytes(out)
