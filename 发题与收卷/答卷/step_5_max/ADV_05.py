import asyncio
from collections import deque
from concurrent.futures import ThreadPoolExecutor
import heapq
import re
import socket
import struct
import threading
import weakref


def reassemble_ipv4_packets(packets: list[bytes]) -> list[dict]:
    def parse(packet):
        if len(packet) < 20:
            return None
        version = packet[0] >> 4
        ihl = packet[0] & 0xF
        if version != 4 or ihl < 5 or ihl > 15 or ihl * 4 > len(packet):
            return None
        total_length = struct.unpack_from(">H", packet, 2)[0]
        if not (ihl * 4 <= total_length <= len(packet)):
            return None
        flags_offset = struct.unpack_from(">H", packet, 6)[0]
        if flags_offset & 0x8000:
            return None
        header = packet[:ihl * 4]
        checksum = sum(struct.unpack(">" + "H" * (len(header) // 2), header))
        while checksum >> 16:
            checksum = (checksum & 0xFFFF) + (checksum >> 16)
        if checksum != 0xFFFF:
            return None
        more = bool(flags_offset & 0x2000)
        fragment_offset = (flags_offset & 0x1FFF) * 8
        payload = packet[ihl * 4:total_length]
        if more or fragment_offset:
            if more and len(payload) % 8:
                return None
            if not payload or fragment_offset + len(payload) > 65535:
                return None
        src = socket.inet_ntoa(packet[12:16])
        dst = socket.inet_ntoa(packet[16:20])
        return (src, dst, packet[9], struct.unpack_from(">H", packet, 4)[0],
                more, fragment_offset, payload)

    complete = []
    groups = {}
    for packet in packets:
        parsed = parse(packet)
        if parsed is None:
            continue
        src, dst, protocol, identification, more, offset, payload = parsed
        key = (src, dst, protocol, identification)
        if not more and offset == 0:
            complete.append((key, payload))
        else:
            groups.setdefault(key, []).append((more, offset, payload))
    for key, fragments in groups.items():
        tails = [fragment for fragment in fragments if not fragment[0]]
        if len(tails) != 1:
            continue
        tail_end = tails[0][1] + len(tails[0][2])
        cursor = 0
        pieces = []
        valid = True
        for _, offset, payload in sorted(fragments, key=lambda item: item[1]):
            if offset != cursor or offset + len(payload) > tail_end:
                valid = False
                break
            pieces.append(payload)
            cursor += len(payload)
        if valid and cursor == tail_end:
            complete.append((key, b"".join(pieces)))
    complete.sort(key=lambda item: item[0])
    return [{"src": key[0], "dst": key[1], "proto": key[2], "id": key[3], "payload": payload}
            for key, payload in complete]
