def encode_bfloat16_stream(raw: bytes, mode: str = "rne") -> bytes:
    if mode not in ("rne", "rtz"):
        raise ValueError("mode 仅支持 'rne' 或 'rtz'")
    if len(raw) % 4 != 0:
        raise ValueError("raw 长度必须是 4 的倍数")
    if not raw:
        return b""

    out = bytearray()
    for i in range(0, len(raw), 4):
        u = int.from_bytes(raw[i:i + 4], "big")
        exp = (u >> 23) & 0xFF
        mant = u & 0x7FFFFF
        sign = u >> 31

        if exp == 0xFF:
            if mant != 0:
                out += b"\x7f\xc0"
            else:
                out += b"\xff\x80" if sign else b"\x7f\x80"
            continue

        if exp == 0 and mant == 0:
            out += b"\x80\x00" if sign else b"\x00\x00"
            continue

        hi = u >> 16
        if mode == "rne":
            lo = u & 0xFFFF
            if lo > 0x8000 or (lo == 0x8000 and (hi & 1)):
                hi += 1
            if (hi & 0x7FFF) > 0x7F7F:
                hi = 0xFF80 if sign else 0x7F80

        out.append((hi >> 8) & 0xFF)
        out.append(hi & 0xFF)

    return bytes(out)
