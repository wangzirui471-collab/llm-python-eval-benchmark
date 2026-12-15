def encode_bfloat16_stream(raw: bytes, mode: str = "rne") -> bytes:
    if mode not in ("rne", "rtz"):
        raise ValueError("unsupported rounding mode")
    if len(raw) % 4 != 0:
        raise ValueError("raw length must be a multiple of 4")
    out = bytearray()
    for offset in range(0, len(raw), 4):
        word = (
            (raw[offset] << 24)
            | (raw[offset + 1] << 16)
            | (raw[offset + 2] << 8)
            | raw[offset + 3]
        )
        sign = word >> 31
        exponent = (word >> 23) & 0xFF
        mantissa = word & 0x7FFFFF
        if exponent == 0xFF:
            if mantissa:
                out.extend((0x7FC0).to_bytes(2, "big"))
            else:
                out.extend((0x7F80 | (0x8000 if sign else 0)).to_bytes(2, "big"))
            continue
        if exponent == 0 and mantissa == 0:
            out.extend((0x8000 if sign else 0).to_bytes(2, "big"))
            continue
        high = word >> 16
        if mode == "rne":
            low = word & 0xFFFF
            if low > 0x8000 or (low == 0x8000 and (high & 1)):
                high += 1
            if (high & 0x7FFF) > 0x7F7F:
                high = 0xFF80 if sign else 0x7F80
        out.extend((high & 0xFFFF).to_bytes(2, "big"))
    return bytes(out)
