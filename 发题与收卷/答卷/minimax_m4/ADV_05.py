def _checksum_ok(header: bytes) -> bool:
    s = 0
    for i in range(0, len(header) - 1, 2):
        s += (header[i] << 8) | header[i + 1]
    while s >> 16:
        s = (s & 0xFFFF) + (s >> 16)
    return s == 0xFFFF


def _ip(b: bytes) -> str:
    return "%d.%d.%d.%d" % (b[0], b[1], b[2], b[3])


def reassemble_ipv4_packets(packets: list[bytes]) -> list[dict]:
    groups: dict = {}
    standalone = []

    for pkt in packets:
        if len(pkt) < 20:
            continue
        ver = pkt[0] >> 4
        ihl = pkt[0] & 0x0F
        if ver != 4 or ihl < 5 or ihl > 15:
            continue
        hlen = ihl * 4
        if hlen > len(pkt):
            continue

        total_length = (pkt[2] << 8) | pkt[3]
        if total_length < hlen or total_length > len(pkt):
            continue

        flags_field = (pkt[6] << 8) | pkt[7]
        if flags_field & 0x8000:
            continue
        mf = 1 if (flags_field & 0x2000) else 0
        offset = (flags_field & 0x1FFF) * 8

        if not _checksum_ok(pkt[:hlen]):
            continue

        payload = pkt[hlen:total_length]

        src = _ip(pkt[12:16])
        dst = _ip(pkt[16:20])
        proto = pkt[9]
        ident = (pkt[4] << 8) | pkt[5]

        if mf == 0 and offset == 0:
            standalone.append((src, dst, proto, ident, payload))
            continue

        if len(payload) == 0:
            continue
        if mf == 1 and (len(payload) % 8) != 0:
            continue
        if offset + len(payload) > 65535:
            continue

        groups.setdefault((src, dst, proto, ident), []).append((offset, mf, payload))

    datagrams = []
    for key, frags in groups.items():
        tails = [f for f in frags if f[1] == 0]
        if len(tails) != 1:
            continue
        tail_end = tails[0][0] + len(tails[0][2])

        frags_sorted = sorted(frags, key=lambda f: f[0])
        cur = 0
        ok = True
        for off, _mf, pl in frags_sorted:
            if off != cur:
                ok = False
                break
            if off + len(pl) > tail_end:
                ok = False
                break
            cur = off + len(pl)
        if not ok or cur != tail_end:
            continue

        data = b"".join(f[2] for f in frags_sorted)
        datagrams.append((key[0], key[1], key[2], key[3], data))

    for (src, dst, proto, ident, data) in standalone:
        datagrams.append((src, dst, proto, ident, data))

    datagrams.sort(key=lambda d: (d[0], d[1], d[2], d[3]))

    return [{"src": d[0], "dst": d[1], "proto": d[2], "id": d[3], "payload": d[4]}
            for d in datagrams]
