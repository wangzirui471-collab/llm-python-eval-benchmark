def _crc8_atm(data: bytes) -> int:
    crc = 0x00
    for byte in data:
        crc ^= byte
        for _ in range(8):
            if crc & 0x80:
                crc = ((crc << 1) ^ 0x07) & 0xFF
            else:
                crc = (crc << 1) & 0xFF
    return crc


def decode_telemetry_frames(data: bytes) -> list[dict]:
    if not data:
        return []
    frames = []
    pos = 0
    n = len(data)
    while pos < n:
        frame_start = pos
        if pos + 2 > n:
            raise ValueError("insufficient bytes for header")
        h = (data[pos] << 8) | data[pos + 1]
        pos += 2
        if (h >> 12) & 0xF != 0xA:
            raise ValueError("bad signature")
        channel = (h >> 9) & 0x7
        count = (h >> 4) & 0x1F
        flags = h & 0xF
        if flags & 0b1100:
            raise ValueError("invalid flags")
        signed = bool(flags & 0x2)
        differential = bool(flags & 0x1)

        if channel <= 2:
            width = 8
        elif channel <= 5:
            width = 12
        else:
            width = 16

        total_bits = count * width
        nbytes = (total_bits + 7) // 8
        if pos + nbytes + 1 > n:
            raise ValueError("insufficient bytes for readings/crc")
        payload = data[pos:pos + nbytes]
        pos += nbytes
        crc_byte = data[pos]
        pos += 1

        # CRC covers header + readings, i.e. frame_start up to the CRC byte.
        if _crc8_atm(data[frame_start:pos - 1]) != crc_byte:
            raise ValueError("crc mismatch")

        # Read count values MSB-first from the bit stream.
        raw_values = []
        bit_pos = 0
        for _ in range(count):
            val = 0
            for _ in range(width):
                byte_idx = bit_pos // 8
                bit_idx = 7 - (bit_pos % 8)
                bit = (payload[byte_idx] >> bit_idx) & 1
                val = (val << 1) | bit
                bit_pos += 1
            raw_values.append(val)

        # Padding bits (after last reading, up to byte boundary) must be zero.
        if bit_pos < total_bits + (8 - total_bits % 8) % 8:
            pad_end = total_bits + (8 - total_bits % 8) % 8
            for bp in range(bit_pos, pad_end):
                byte_idx = bp // 8
                bit_idx = 7 - (bp % 8)
                if (payload[byte_idx] >> bit_idx) & 1:
                    raise ValueError("nonzero padding bits")

        # Sign extension.
        def to_signed(v):
            if signed and v >= (1 << (width - 1)):
                return v - (1 << width)
            return v

        decoded = []
        prev = 0
        for i, rv in enumerate(raw_values):
            sv = to_signed(rv)
            if differential and i > 0:
                sv = prev + sv
            decoded.append(sv)
            prev = sv

        frames.append({"channel": channel, "values": decoded})
    return frames
