import re


_KINDS = {"file", "dir", "symlink", "hardlink"}
_DRIVE = re.compile(r"^[A-Za-z]:")


def validate_archive_manifest(entries: list[dict]) -> dict:
    nodes: dict[str, dict] = {}
    accepted: list[str] = []
    rejected: list[dict] = []

    def syntax(path):
        if (not isinstance(path, str) or not path or "\x00" in path
                or "\\" in path or path.startswith("/") or _DRIVE.match(path)):
            return None, "INVALID_PATH"
        raw = path.split("/")
        if ".." in raw:
            return None, "PATH_TRAVERSAL"
        comps = [c for c in raw if c not in ("", ".")]
        if not comps:
            return None, "INVALID_PATH"
        return comps, None

    def normalize_target(target, base):
        out = []
        for c in list(base) + [c for c in target.split("/") if c not in ("", ".")]:
            if c == "..":
                if not out:
                    return None
                out.pop()
            else:
                out.append(c)
        return "/".join(out)

    def resolve(comps, create=True, last_is_target=False):
        cur = []
        queue = list(comps)
        hops = 0
        created = []
        while queue:
            c = queue.pop(0)
            is_last = not queue
            cand = cur + [c]
            p = "/".join(cand)
            node = nodes.get(p)
            if node is None:
                if not create:
                    return None, "MISSING", created
                nodes[p] = {"kind": "dir", "implicit": True}
                created.append(p)
                cur = cand
                continue
            k = node["kind"]
            if k == "symlink":
                hops += 1
                if hops > 40:
                    return None, "SYMLINK_LOOP", created
                t = node["target"]
                queue = (t.split("/") if t else []) + queue
                cur = []
                continue
            if k == "file":
                if last_is_target and is_last:
                    cur = cand
                    continue
                return None, "NOT_A_DIRECTORY", created
            cur = cand
        return cur, None, created

    for idx, entry in enumerate(entries):
        kind = entry.get("kind")
        if kind not in _KINDS:
            raise ValueError("unknown entry kind")
        comps, why = syntax(entry.get("path"))
        if why:
            rejected.append({"index": idx, "reason": why})
            continue
        parent = []
        reason = None
        created = []
        if len(comps) > 1:
            parent, reason, created = resolve(comps[:-1])
        name = comps[-1]
        full = "/".join(parent + [name])
        existing = nodes.get(full)
        if reason is None and existing is not None:
            if not (kind == "dir" and existing["kind"] == "dir" and existing["implicit"]):
                reason = "DUPLICATE"
        if reason is None:
            if kind == "symlink":
                target = entry.get("target")
                if (not isinstance(target, str) or not target or "\x00" in target
                        or "\\" in target or target.startswith("/") or _DRIVE.match(target)):
                    reason = "SYMLINK_ESCAPE"
                else:
                    norm = normalize_target(target, parent)
                    if norm is None:
                        reason = "SYMLINK_ESCAPE"
                    else:
                        nodes[full] = {"kind": "symlink", "implicit": False, "target": norm}
            elif kind == "hardlink":
                target = entry.get("target")
                tc, w = syntax(target)
                if w:
                    reason = "DANGLING_HARDLINK"
                else:
                    rp, rr, _ = resolve(tc, create=False, last_is_target=True)
                    nd = nodes.get("/".join(rp)) if rr is None else None
                    if rr or nd is None or nd["kind"] != "file":
                        reason = "DANGLING_HARDLINK"
                    else:
                        nodes[full] = {"kind": "file", "implicit": False}
            elif kind == "dir":
                if existing is not None:
                    existing["implicit"] = False
                else:
                    nodes[full] = {"kind": "dir", "implicit": False}
            else:
                nodes[full] = {"kind": "file", "implicit": False}
        if reason:
            for p in created:
                nd = nodes.get(p)
                if nd is not None and nd["implicit"]:
                    del nodes[p]
            rejected.append({"index": idx, "reason": reason})
        else:
            accepted.append(full)
    return {"accepted": accepted, "rejected": rejected}
