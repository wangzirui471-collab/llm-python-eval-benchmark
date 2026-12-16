import asyncio
from collections import deque
from concurrent.futures import ThreadPoolExecutor
import heapq
import re
import socket
import struct
import threading
import weakref


def decode_telemetry_frames(data: bytes) -> list[dict]:
    def crc8(block):
        value = 0
        for byte in block:
            value ^= byte
            for _ in range(8):
                value = ((value << 1) ^ 0x07) & 0xFF if value & 0x80 else (value << 1) & 0xFF
        return value

    output = []
    offset = 0
    while offset < len(data):
        if offset + 2 > len(data):
            raise ValueError("truncated header")
        header = struct.unpack_from(">H", data, offset)[0]
        if header >> 12 != 0xA:
            raise ValueError("bad signature")
        channel = (header >> 9) & 0x7
        count = (header >> 4) & 0x1F
        flags = header & 0xF
        if flags & 0xC:
            raise ValueError("bad flags")
        width = 8 if channel <= 2 else (12 if channel <= 5 else 16)
        byte_count = (count * width + 7) // 8
        end = offset + 2 + byte_count
        if end + 1 > len(data):
            raise ValueError("truncated frame")
        if crc8(data[offset:end]) != data[end]:
            raise ValueError("bad crc")
        payload = data[offset + 2:end]
        if count * width % 8 and payload[-1] & ((1 << (8 - count * width % 8)) - 1):
            raise ValueError("nonzero padding")
        values = []
        accumulator = 0
        for index in range(count):
            bit_start = index * width
            byte_start, bit_offset = divmod(bit_start, 8)
            value = 0
            consumed = 0
            while consumed < width:
                byte = payload[byte_start]
                available = 8 - bit_offset
                take = min(available, width - consumed)
                part = (byte >> (available - take)) & ((1 << take) - 1)
                value = (value << take) | part
                consumed += take
                byte_start += 1
                bit_offset = 0
            if flags & 0x2 and value & (1 << (width - 1)):
                value -= 1 << width
            if flags & 0x1:
                accumulator = value if index == 0 else accumulator + value
                values.append(accumulator)
            else:
                values.append(value)
        output.append({"channel": channel, "values": values})
        offset = end + 1
    return output
