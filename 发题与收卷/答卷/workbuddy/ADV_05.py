def _checksum_ok(header: bytes) -> bool:
    total = 0
    for i in range(0, len(header), 2):
        total += (header[i] << 8) | header[i + 1]
    while total >> 16:
        total = (total & 0xFFFF) + (total >> 16)
    return total == 0xFFFF


def reassemble_ipv4_packets(packets: list[bytes]) -> list[dict]:
    groups = {}  # key -> list of (offset, payload, MF)

    for pkt in packets:
        if len(pkt) < 20:
            continue
        first = pkt[0]
        version = first >> 4
        ihl = first & 0xF
        if version != 4 or not (5 <= ihl <= 15):
            continue
        hlen = ihl * 4
        if hlen > len(pkt):
            continue
        total_length = (pkt[2] << 8) | pkt[3]
        if not (hlen <= total_length <= len(pkt)):
            continue
        header = pkt[:hlen]
        if not _checksum_ok(header):
            continue
        frag_field = (pkt[6] << 8) | pkt[7]
        if frag_field & 0x8000:  # reserved bit must be 0
            continue
        mf = bool(frag_field & 0x2000)
        offset = (frag_field & 0x1FFF) * 8
        proto = pkt[9]
        ident = (pkt[4] << 8) | pkt[5]
        src = ".".join(str(b) for b in pkt[12:16])
        dst = ".".join(str(b) for b in pkt[16:20])
        payload = pkt[hlen:total_length]

        if not mf and offset == 0:
            # Complete unfragmented datagram - unique by itself.
            key = (src, dst, proto, ident)
            groups.setdefault(key, []).append((0, payload, 0, True))
            continue

        # Fragment validity.
        if mf and len(payload) % 8 != 0:
            continue
        if len(payload) == 0:
            continue
        if offset + len(payload) > 65535:
            continue
        key = (src, dst, proto, ident)
        groups.setdefault(key, []).append((offset, payload, 1 if mf else 0, False))

    results = []
    for key in sorted(groups):
        frags = groups[key]
        src, dst, proto, ident = key
        complete = [f for f in frags if f[3]]  # unfragmented
        if complete:
            if len(frags) == 1:
                results.append({
                    "src": src, "dst": dst, "proto": proto,
                    "id": ident, "payload": complete[0][1],
                })
            continue

        pieces = [(f[0], f[1], f[2]) for f in frags]
        # Exactly one tail (MF==0).
        tails = [p for p in pieces if p[2] == 0]
        if len(tails) != 1:
            continue
        tail = tails[0]
        tail_end = tail[0] + len(tail[1])
        # Sort by offset; check start at 0, no overlap, no gap, no overrun.
        pieces.sort(key=lambda x: x[0])
        if pieces[0][0] != 0:
            continue
        cursor = 0
        buffer = bytearray()
        valid = True
        for off, data, mf in pieces:
            if off != cursor:
                valid = False
                break
            if off + len(data) > tail_end:
                valid = False
                break
            buffer.extend(data)
            cursor = off + len(data)
        if not valid or cursor != tail_end:
            continue
        results.append({
            "src": src, "dst": dst, "proto": proto,
            "id": ident, "payload": bytes(buffer[:tail_end]),
        })
    return results
