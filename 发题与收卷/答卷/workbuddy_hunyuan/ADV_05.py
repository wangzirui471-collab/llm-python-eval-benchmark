def reassemble_ipv4_packets(packets: list[bytes]) -> list[dict]:
    groups: dict[tuple, dict] = {}
    out = []

    for packet in packets:
        if len(packet) < 20:
            continue
        first = packet[0]
        if (first >> 4) != 4:
            continue
        ihl = first & 0xF
        if ihl < 5 or ihl > 15:
            continue
        hlen = ihl * 4
        if hlen > len(packet):
            continue
        total_length = int.from_bytes(packet[2:4], "big")
        if total_length < hlen or total_length > len(packet):
            continue
        ff = int.from_bytes(packet[6:8], "big")
        if ff & 0x8000:
            continue
        mf = bool(ff & 0x2000)
        offset = (ff & 0x1FFF) * 8
        s = 0
        head = packet[:hlen]
        for i in range(0, hlen, 2):
            s += int.from_bytes(head[i:i + 2], "big")
        while s >> 16:
            s = (s & 0xFFFF) + (s >> 16)
        if s != 0xFFFF:
            continue
        src = ".".join(str(b) for b in packet[12:16])
        dst = ".".join(str(b) for b in packet[16:20])
        proto = packet[9]
        ident = int.from_bytes(packet[4:6], "big")
        key = (src, dst, proto, ident)
        payload = packet[hlen:total_length]

        if not mf and offset == 0:
            out.append({"src": src, "dst": dst, "proto": proto, "id": ident, "payload": payload})
            continue
        if (mf and len(payload) % 8 != 0) or len(payload) == 0:
            continue
        if offset + len(payload) > 65535:
            continue
        g = groups.setdefault(key, {"frags": [], "tails": 0})
        g["frags"].append((offset, payload, mf))
        if not mf:
            g["tails"] += 1

    for key, g in groups.items():
        if g["tails"] != 1:
            continue
        frags = sorted(g["frags"], key=lambda x: x[0])
        tail = next(f for f in frags if not f[2])
        end = tail[0] + len(tail[1])
        cursor = 0
        ok = True
        buf = bytearray()
        for off, data, mf in frags:
            if off != cursor or off + len(data) > end:
                ok = False
                break
            buf += data
            cursor = off + len(data)
        if not ok or cursor != end:
            continue
        src, dst, proto, ident = key
        out.append({"src": src, "dst": dst, "proto": proto, "id": ident, "payload": bytes(buf)})
    out.sort(key=lambda d: (d["src"], d["dst"], d["proto"], d["id"]))
    return out
