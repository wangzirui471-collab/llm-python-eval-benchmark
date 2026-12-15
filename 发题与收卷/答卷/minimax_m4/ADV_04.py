def _crc8(data: bytes) -> int:
    crc = 0
    for b in data:
        crc ^= b
        for _ in range(8):
            if crc & 0x80:
                crc = ((crc << 1) ^ 0x07) & 0xFF
            else:
                crc = (crc << 1) & 0xFF
    return crc


def decode_telemetry_frames(data: bytes) -> list[dict]:
    out = []
    i = 0
    n = len(data)

    while i < n:
        if i + 2 > n:
            raise ValueError("帧头部字节不足")
        h = (data[i] << 8) | data[i + 1]

        sig = (h >> 12) & 0xF
        if sig != 0xA:
            raise ValueError("帧签名非法")
        channel = (h >> 9) & 0x7
        count = (h >> 4) & 0x1F
        flags = h & 0xF
        if flags & 0b1100:
            raise ValueError("保留标志位必须为 0")

        if channel <= 2:
            width = 8
        elif channel <= 5:
            width = 12
        else:
            width = 16

        nbytes = (count * width + 7) // 8
        if i + 2 + nbytes + 1 > n:
            raise ValueError("帧数据字节不足")

        payload = data[i:i + 2 + nbytes]
        crc = data[i + 2 + nbytes]
        if _crc8(payload) != crc:
            raise ValueError("CRC-8 校验失败")

        bits = int.from_bytes(data[i + 2:i + 2 + nbytes], "big")
        total_bits = nbytes * 8
        used_bits = count * width

        vals = []
        mask = (1 << width) - 1
        for k in range(count):
            shift = total_bits - (k + 1) * width
            vals.append((bits >> shift) & mask)

        if total_bits > used_bits:
            pad = bits & ((1 << (total_bits - used_bits)) - 1)
            if pad != 0:
                raise ValueError("补位必须全为 0")

        if flags & 0x2:
            sign_bit = 1 << (width - 1)
            full = 1 << width
            vals = [v - full if (v & sign_bit) else v for v in vals]

        if flags & 0x1:
            acc = []
            s = 0
            for idx, v in enumerate(vals):
                s = v if idx == 0 else s + v
                acc.append(s)
            vals = acc

        out.append({"channel": channel, "values": vals})
        i += 2 + nbytes + 1

    return out
