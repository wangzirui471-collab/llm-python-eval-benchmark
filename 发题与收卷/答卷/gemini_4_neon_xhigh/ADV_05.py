import struct


def _ipv4_checksum_ok(header: bytes) -> bool:
    s = 0
    for i in range(0, len(header), 2):
        s += (header[i] << 8) | header[i + 1]
    while s >> 16:
        s = (s & 0xFFFF) + (s >> 16)
    return s == 0xFFFF


def reassemble_ipv4_packets(packets: list[bytes]) -> list[dict]:
    groups: dict[tuple[str, str, int, int], list[tuple[int, bool, bytes]]] = {}
    complete: dict[tuple[str, str, int, int], bytes] = {}
    poisoned: set[tuple[str, str, int, int]] = set()

    for pkt in packets:
        if len(pkt) < 20:
            continue
        ver_ihl = pkt[0]
        if (ver_ihl >> 4) != 4:
            continue
        ihl = ver_ihl & 0xF
        ihl_bytes = ihl * 4
        if ihl < 5 or ihl_bytes > len(pkt):
            continue
        total_len = struct.unpack_from(">H", pkt, 2)[0]
        if total_len < ihl_bytes or total_len > len(pkt):
            continue
        ident, flags_frag = struct.unpack_from(">HH", pkt, 4)
        if flags_frag & 0x8000:
            continue
        if not _ipv4_checksum_ok(pkt[:ihl_bytes]):
            continue

        mf = bool(flags_frag & 0x2000)
        offset = (flags_frag & 0x1FFF) * 8
        proto = pkt[9]
        src = ".".join(str(b) for b in pkt[12:16])
        dst = ".".join(str(b) for b in pkt[16:20])
        payload = pkt[ihl_bytes:total_len]
        key = (src, dst, proto, ident)

        if not mf and offset == 0:
            if key in complete or key in groups:
                poisoned.add(key)
            else:
                complete[key] = payload
            continue

        if len(payload) == 0 or (mf and len(payload) % 8 != 0) or offset + len(payload) > 65535:
            continue
        if key in complete:
            poisoned.add(key)
            continue
        groups.setdefault(key, []).append((offset, mf, payload))

    out: list[dict] = []
    for key, pl in complete.items():
        if key not in poisoned:
            src, dst, proto, ident = key
            out.append({"src": src, "dst": dst, "proto": proto, "id": ident, "payload": pl})

    for key, frags in groups.items():
        if key in poisoned:
            continue
        last_frags = [f for f in frags if not f[1]]
        if len(last_frags) != 1:
            continue
        total_end = last_frags[0][0] + len(last_frags[0][2])
        frags.sort(key=lambda x: x[0])
        cur = 0
        ok = True
        chunks: list[bytes] = []
        for off, _, pl in frags:
            if off != cur or off + len(pl) > total_end:
                ok = False
                break
            chunks.append(pl)
            cur += len(pl)
        if ok and cur == total_end:
            src, dst, proto, ident = key
            out.append({"src": src, "dst": dst, "proto": proto, "id": ident, "payload": b"".join(chunks)})

    out.sort(key=lambda d: (d["src"], d["dst"], d["proto"], d["id"]))
    return out
