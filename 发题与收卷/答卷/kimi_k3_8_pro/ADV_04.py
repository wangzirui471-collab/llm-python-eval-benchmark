def decode_telemetry_frames(data: bytes) -> list[dict]:
    result = []
    offset = 0
    while offset < len(data):
        if len(data) - offset < 2:
            raise ValueError("incomplete frame header")
        header = int.from_bytes(data[offset:offset + 2], "big")
        if header >> 12 != 0xA:
            raise ValueError("invalid signature")
        channel = (header >> 9) & 0x7
        count = (header >> 4) & 0x1F
        flags = header & 0xF
        if flags & 0b1100:
            raise ValueError("invalid flags")
        width = 8 if channel <= 2 else (12 if channel <= 5 else 16)
        bit_count = count * width
        payload_size = (bit_count + 7) // 8
        frame_end = offset + 2 + payload_size + 1
        if frame_end > len(data):
            raise ValueError("incomplete frame")
        payload = data[offset + 2:offset + 2 + payload_size]
        padding = payload_size * 8 - bit_count
        if padding and payload and payload[-1] & ((1 << padding) - 1):
            raise ValueError("nonzero padding bits")
        values = []
        previous = 0
        for index in range(count):
            value = 0
            for bit_index in range(index * width, (index + 1) * width):
                byte = payload[bit_index // 8]
                bit = (byte >> (7 - bit_index % 8)) & 1
                value = (value << 1) | bit
            if flags & 0x2 and value & (1 << (width - 1)):
                value -= 1 << width
            if flags & 0x1:
                value = previous + value if index else value
            values.append(value)
            previous = value
        crc = 0
        for byte in data[offset:offset + 2 + payload_size]:
            crc ^= byte
            for _ in range(8):
                crc = ((crc << 1) ^ 0x07) & 0xFF if crc & 0x80 else (crc << 1) & 0xFF
        if crc != data[frame_end - 1]:
            raise ValueError("CRC mismatch")
        result.append({"channel": channel, "values": values})
        offset = frame_end
    return result
