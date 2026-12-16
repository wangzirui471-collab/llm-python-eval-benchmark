import struct


def encode_bfloat16_stream(raw: bytes, mode: str = "rne") -> bytes:
    if mode not in ("rne", "rtz"):
        raise ValueError(f"Unsupported mode: {mode}")
    if len(raw) % 4 != 0:
        raise ValueError("raw length must be a multiple of 4")
    if not raw:
        return b""

    out = bytearray(len(raw) // 2)
    idx = 0
    for (u,) in struct.iter_unpack(">I", raw):
        exp = (u >> 23) & 0xFF
        mant = u & 0x7FFFFF
        if exp == 0xFF:
            bf = 0x7FC0 if mant != 0 else (u >> 16)
        elif (u & 0x7FFFFFFF) == 0:
            bf = u >> 16
        else:
            hi = u >> 16
            if mode == "rne":
                lo = u & 0xFFFF
                if lo > 0x8000 or (lo == 0x8000 and (hi & 1)):
                    hi += 1
                    if (hi & 0x7FFF) > 0x7F7F:
                        hi = (hi & 0x8000) | 0x7F80
            bf = hi
        struct.pack_into(">H", out, idx, bf)
        idx += 2

    return bytes(out)
