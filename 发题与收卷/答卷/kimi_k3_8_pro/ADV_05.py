def reassemble_ipv4_packets(packets: list[bytes]) -> list[dict]:
    datagrams = []
    groups = {}
    invalid_groups = set()
    for packet in packets:
        if len(packet) < 20:
            continue
        version = packet[0] >> 4
        ihl = packet[0] & 0xF
        header_length = ihl * 4
        if version != 4 or not 5 <= ihl <= 15 or header_length > len(packet):
            continue
        total_length = int.from_bytes(packet[2:4], "big")
        if total_length < header_length or total_length > len(packet):
            continue
        flags = int.from_bytes(packet[6:8], "big")
        if flags & 0x8000:
            continue
        checksum = 0
        for index in range(0, header_length, 2):
            checksum += int.from_bytes(packet[index:index + 2], "big")
            checksum = (checksum & 0xFFFF) + (checksum >> 16)
        checksum = (checksum & 0xFFFF) + (checksum >> 16)
        if checksum != 0xFFFF:
            continue
        more_fragments = bool(flags & 0x2000)
        fragment_offset = (flags & 0x1FFF) * 8
        payload = packet[header_length:total_length]
        source = ".".join(str(byte) for byte in packet[12:16])
        destination = ".".join(str(byte) for byte in packet[16:20])
        key = (source, destination, packet[9], int.from_bytes(packet[4:6], "big"))
        if not more_fragments and fragment_offset == 0:
            datagrams.append((key, payload))
            continue
        if len(payload) == 0 or (more_fragments and len(payload) % 8 != 0):
            continue
        if fragment_offset + len(payload) > 65535:
            continue
        groups.setdefault(key, []).append((fragment_offset, fragment_offset + len(payload), more_fragments, payload))
    for key, fragments in groups.items():
        if key in invalid_groups:
            continue
        intervals = sorted(fragments, key=lambda item: item[0])
        tails = [fragment for fragment in fragments if not fragment[2]]
        if len(tails) != 1:
            continue
        tail_end = tails[0][1]
        position = 0
        valid = True
        previous = None
        for start, end, _, _ in intervals:
            if previous is not None and start < previous:
                valid = False
                break
            if end > tail_end or start != position:
                valid = False
                break
            position = end
            previous = end
        if not valid or position != tail_end:
            continue
        payload = b"".join(fragment[3] for fragment in intervals)
        datagrams.append((key, payload))
    datagrams.sort(key=lambda item: item[0])
    return [
        {"src": key[0], "dst": key[1], "proto": key[2], "id": key[3], "payload": payload}
        for key, payload in datagrams
    ]
