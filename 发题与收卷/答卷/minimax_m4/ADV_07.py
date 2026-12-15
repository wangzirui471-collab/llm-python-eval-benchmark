import re

_DRIVE = re.compile(r"^[A-Za-z]:")


class _Reject(Exception):
    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason


def validate_archive_manifest(entries: list[dict]) -> dict:
    for e in entries:
        if e.get("kind") not in ("file", "dir", "symlink", "hardlink"):
            raise ValueError("非法 kind: %r" % (e.get("kind"),))

    nodes: dict = {}
    accepted: list[str] = []
    rejected: list[dict] = []

    def norm_components(p):
        if not isinstance(p, str) or p == "" or "\x00" in p or "\\" in p \
                or p.startswith("/") or _DRIVE.match(p):
            raise _Reject("INVALID_PATH")
        comps = p.split("/")
        if any(c == ".." for c in comps):
            raise _Reject("PATH_TRAVERSAL")
        out = [c for c in comps if c not in ("", ".")]
        if not out:
            raise _Reject("INVALID_PATH")
        return out

    def resolve_parent(parent_comps, created):
        cur = []
        hops = 0
        pending = list(parent_comps)
        while pending:
            c = pending.pop(0)
            if c in ("", "."):
                continue
            if c == "..":
                raise _Reject("PATH_TRAVERSAL")
            cand = tuple(cur + [c])
            node = nodes.get(cand)
            if node is None:
                nodes[cand] = {"type": "dir", "implicit": True, "target": None}
                created.append(cand)
                cur.append(c)
                continue
            t = node["type"]
            if t == "dir":
                cur.append(c)
            elif t == "file":
                raise _Reject("NOT_A_DIRECTORY")
            else:
                hops += 1
                if hops > 40:
                    raise _Reject("SYMLINK_LOOP")
                pending = list(node["target"]) + pending
                cur = []
        return cur

    def resolve_full(comps):
        cur = []
        hops = 0
        pending = list(comps)
        while pending:
            c = pending.pop(0)
            if c in ("", "."):
                continue
            if c == "..":
                if not cur:
                    return None
                cur.pop()
                continue
            cand = tuple(cur + [c])
            node = nodes.get(cand)
            if node is None:
                return None
            t = node["type"]
            if t == "symlink":
                hops += 1
                if hops > 40:
                    return None
                pending = list(node["target"]) + pending
                cur = []
                continue
            if t == "file" and pending:
                return None
            cur.append(c)
        node = nodes.get(tuple(cur))
        if node is None:
            return None
        return node["type"]

    for idx, e in enumerate(entries):
        kind = e.get("kind")
        created = []
        try:
            comps = norm_components(e.get("path"))
            parent = resolve_parent(comps[:-1], created)
            last = comps[-1]
            full = tuple(parent + [last])

            existing = nodes.get(full)
            if existing is not None:
                if kind == "dir" and existing["type"] == "dir" and existing.get("implicit"):
                    existing["implicit"] = False
                    accepted.append("/".join(full))
                    continue
                raise _Reject("DUPLICATE")

            if kind == "dir":
                nodes[full] = {"type": "dir", "implicit": False, "target": None}

            elif kind == "file":
                nodes[full] = {"type": "file", "implicit": False, "target": None}

            elif kind == "symlink":
                tgt = e.get("target")
                if not isinstance(tgt, str) or tgt == "" or "\x00" in tgt or "\\" in tgt \
                        or tgt.startswith("/") or _DRIVE.match(tgt):
                    raise _Reject("SYMLINK_ESCAPE")
                base = list(parent)
                for c in tgt.split("/"):
                    if c in ("", "."):
                        continue
                    if c == "..":
                        if not base:
                            raise _Reject("SYMLINK_ESCAPE")
                        base.pop()
                    else:
                        base.append(c)
                nodes[full] = {"type": "symlink", "implicit": False, "target": tuple(base)}

            else:
                tgt = e.get("target")
                try:
                    tcomps = norm_components(tgt)
                except _Reject:
                    raise _Reject("DANGLING_HARDLINK")
                if resolve_full(tcomps) != "file":
                    raise _Reject("DANGLING_HARDLINK")
                nodes[full] = {"type": "file", "implicit": False, "target": None}

            accepted.append("/".join(full))

        except _Reject as r:
            for c in reversed(created):
                nodes.pop(c, None)
            rejected.append({"index": idx, "reason": r.reason})

    return {"accepted": accepted, "rejected": rejected}
