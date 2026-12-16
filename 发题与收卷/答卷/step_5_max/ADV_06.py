import asyncio
from collections import deque
from concurrent.futures import ThreadPoolExecutor
import heapq
import re
import socket
import struct
import threading
import weakref


def encode_bfloat16_stream(raw: bytes, mode: str = "rne") -> bytes:
    if mode not in ("rne", "rtz"):
        raise ValueError("unsupported mode")
    if len(raw) % 4:
        raise ValueError("raw length must be divisible by four")
    output = bytearray()
    for offset in range(0, len(raw), 4):
        value = struct.unpack_from(">I", raw, offset)[0]
        exponent = (value >> 23) & 0xFF
        fraction = value & 0x7FFFFF
        if exponent == 0xFF:
            if fraction:
                result = 0x7FC0
            else:
                result = value >> 16
        else:
            result = value >> 16
            if mode == "rne":
                low = value & 0xFFFF
                if low > 0x8000 or (low == 0x8000 and result & 1):
                    result += 1
                if (result & 0x7FFF) > 0x7F7F:
                    result = 0xFF80 if value & 0x80000000 else 0x7F80
        output.extend(struct.pack(">H", result))
    return bytes(output)
