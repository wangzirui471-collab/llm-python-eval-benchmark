import re

_DRIVE_RE = re.compile(r"^[A-Za-z]:")


def validate_archive_manifest(entries: list[dict]) -> dict:
    # nodes: path -> {"kind": "dir"|"file"|"symlink", "implicit": bool, "target": str}
    nodes: dict[str, dict] = {}
    accepted: list[str] = []
    rejected: list[dict] = []

    def check_syntax(p) -> tuple[str | None, list[str]]:
        if not isinstance(p, str) or not p or "\x00" in p or "\\" in p or p.startswith("/") or _DRIVE_RE.match(p):
            return "INVALID_PATH", []
        raw_parts = p.split("/")
        if any(seg == ".." for seg in raw_parts):
            return "PATH_TRAVERSAL", []
        parts = [seg for seg in raw_parts if seg and seg != "."]
        if not parts:
            return "INVALID_PATH", []
        return None, parts

    def resolve_parent(parts: list[str]) -> tuple[str | None, list[str], list[str]]:
        # Returns (err, resolved_parent_parts, newly_implicit_dirs)
        cur: list[str] = []
        created: list[str] = []
        queue = list(parts)
        hops = 0
        while queue:
            seg = queue.pop(0)
            cand = "/".join(cur + [seg])
            nd = nodes.get(cand)
            if nd is None:
                nodes[cand] = {"kind": "dir", "implicit": True, "target": ""}
                created.append(cand)
                cur.append(seg)
            elif nd["kind"] == "dir":
                cur.append(seg)
            elif nd["kind"] == "file":
                return "NOT_A_DIRECTORY", [], created
            elif nd["kind"] == "symlink":
                hops += 1
                if hops > 40:
                    return "SYMLINK_LOOP", [], created
                tgt_parts = [s for s in nd["target"].split("/") if s]
                cur = []
                queue = tgt_parts + queue
        return None, cur, created

    def rollback(created: list[str]) -> None:
        for p in reversed(created):
            nodes.pop(p, None)

    def resolve_existing_file(parts: list[str]) -> bool:
        cur: list[str] = []
        queue = list(parts)
        hops = 0
        while queue:
            seg = queue.pop(0)
            cand = "/".join(cur + [seg])
            nd = nodes.get(cand)
            if nd is None:
                return False
            if nd["kind"] == "symlink":
                hops += 1
                if hops > 40:
                    return False
                tgt_parts = [s for s in nd["target"].split("/") if s]
                cur = []
                queue = tgt_parts + queue
            elif nd["kind"] == "dir":
                if not queue:
                    return False
                cur.append(seg)
            elif nd["kind"] == "file":
                return not queue
        return False

    for idx, entry in enumerate(entries):
        kind = entry.get("kind")
        if kind not in ("file", "dir", "symlink", "hardlink"):
            raise ValueError(f"Invalid kind: {kind}")

        err, parts = check_syntax(entry.get("path"))
        if err:
            rejected.append({"index": idx, "reason": err})
            continue

        err, parent_parts, created = resolve_parent(parts[:-1])
        if err:
            rollback(created)
            rejected.append({"index": idx, "reason": err})
            continue

        full_path = "/".join(parent_parts + [parts[-1]])
        existing = nodes.get(full_path)
        if existing is not None:
            if kind == "dir" and existing["kind"] == "dir" and existing["implicit"]:
                existing["implicit"] = False
                accepted.append(full_path)
            else:
                rollback(created)
                rejected.append({"index": idx, "reason": "DUPLICATE"})
            continue

        if kind == "symlink":
            tgt = entry.get("target")
            if not isinstance(tgt, str) or not tgt or "\x00" in tgt or "\\" in tgt or tgt.startswith("/") or _DRIVE_RE.match(tgt):
                rollback(created)
                rejected.append({"index": idx, "reason": "SYMLINK_ESCAPE"})
                continue
            stack = list(parent_parts)
            escaped = False
            for seg in tgt.split("/"):
                if not seg or seg == ".":
                    continue
                if seg == "..":
                    if not stack:
                        escaped = True
                        break
                    stack.pop()
                else:
                    stack.append(seg)
            if escaped:
                rollback(created)
                rejected.append({"index": idx, "reason": "SYMLINK_ESCAPE"})
                continue
            nodes[full_path] = {"kind": "symlink", "implicit": False, "target": "/".join(stack)}
            accepted.append(full_path)
        elif kind == "hardlink":
            terr, tparts = check_syntax(entry.get("target"))
            if terr or not resolve_existing_file(tparts):
                rollback(created)
                rejected.append({"index": idx, "reason": "DANGLING_HARDLINK"})
                continue
            nodes[full_path] = {"kind": "file", "implicit": False, "target": ""}
            accepted.append(full_path)
        elif kind == "dir":
            nodes[full_path] = {"kind": "dir", "implicit": False, "target": ""}
            accepted.append(full_path)
        else:
            nodes[full_path] = {"kind": "file", "implicit": False, "target": ""}
            accepted.append(full_path)

    return {"accepted": accepted, "rejected": rejected}
