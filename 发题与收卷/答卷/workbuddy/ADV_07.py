import re

_DRIVE = re.compile(r"^[A-Za-z]:")


def _syntax_check(path):
    """Return (parts, reason). parts is normalized component list."""
    if not isinstance(path, str) or path == "" or "\x00" in path or "\\" in path:
        return None, "INVALID_PATH"
    if path.startswith("/") or _DRIVE.match(path):
        return None, "INVALID_PATH"
    parts = path.split("/")
    for p in parts:
        if p == "..":
            return None, "PATH_TRAVERSAL"
    norm = [p for p in parts if p not in ("", ".")]
    if not norm:
        return None, "INVALID_PATH"
    return norm, None


def validate_archive_manifest(entries: list[dict]) -> dict:
    # vfs: path tuple -> {"type": "dir"|"file"|"symlink", "implicit": bool, "target": tuple}
    vfs = {}
    accepted = []
    rejected = []

    def resolve_parent(parts, depth=0):
        """Resolve all path components including parent symlinks.
        Returns (resolved_tuple, reason). Creates implicit dirs only on success."""
        resolved = []
        created = []
        for idx, comp in enumerate(parts):
            is_last = idx == len(parts) - 1
            key = tuple(resolved + [comp])
            node = vfs.get(key)
            if node is not None and node["type"] == "symlink":
                # Follow symlink (only meaningful for parent components).
                tgt = node["target"]
                new_parts = list(tgt)
                # Re-resolve base + link target + remaining components.
                remaining = parts[idx + 1:]
                combined = list(resolved) + new_parts + remaining
                if depth + 1 > 40:
                    return None, "SYMLINK_LOOP", created
                return resolve_parent(combined, depth + 1)
            if node is not None and node["type"] == "file":
                if not is_last:
                    return None, "NOT_A_DIRECTORY", created
            if node is None:
                if is_last:
                    resolved.append(comp)
                else:
                    resolved.append(comp)
                    vfs[tuple(resolved)] = {"type": "dir", "implicit": True}
                    created.append(tuple(resolved))
            else:
                resolved.append(comp)
        return tuple(resolved), None, created

    def rollback(created):
        for key in created:
            node = vfs.get(key)
            if node is not None and node.get("implicit"):
                del vfs[key]

    for idx, entry in enumerate(entries):
        kind = entry.get("kind")
        if kind not in ("file", "dir", "symlink", "hardlink"):
            raise ValueError("invalid kind")

        parts, reason = _syntax_check(entry.get("path"))
        if reason:
            rejected.append({"index": idx, "reason": reason})
            continue

        resolved, reason, created = resolve_parent(parts)
        if reason:
            rollback(created)
            rejected.append({"index": idx, "reason": reason})
            continue

        full = resolved
        existing = vfs.get(full)

        if kind == "symlink":
            target = entry.get("target")
            ok = (
                isinstance(target, str) and target != ""
                and "\x00" not in target and "\\" not in target
                and not target.startswith("/") and not _DRIVE.match(target)
            )
            if not ok:
                rollback(created)
                rejected.append({"index": idx, "reason": "INVALID_PATH"})
                continue
            # Lexically normalize target relative to symlink's directory.
            base = list(full[:-1])
            stack = list(base)
            escaping = False
            for seg in target.split("/"):
                if seg in ("", "."):
                    continue
                if seg == "..":
                    if stack:
                        stack.pop()
                    else:
                        escaping = True
                        break
                else:
                    stack.append(seg)
            if escaping:
                rollback(created)
                rejected.append({"index": idx, "reason": "SYMLINK_ESCAPE"})
                continue
            if existing is not None:
                rollback(created)
                rejected.append({"index": idx, "reason": "DUPLICATE"})
                continue
            vfs[full] = {"type": "symlink", "target": tuple(stack), "implicit": False}
            accepted.append("/".join(full))

        elif kind == "hardlink":
            target = entry.get("target")
            tparts, treason = _syntax_check(target)
            if treason:
                rollback(created)
                rejected.append({"index": idx, "reason": "DANGLING_HARDLINK"})
                continue
            tresolved, rreason, tcreated = resolve_parent(tparts)
            if rreason:
                rollback(tcreated); rollback(created)
                rejected.append({"index": idx, "reason": "DANGLING_HARDLINK"})
                continue
            tnode = vfs.get(tresolved)
            if tnode is None or tnode["type"] != "file":
                rollback(tcreated); rollback(created)
                rejected.append({"index": idx, "reason": "DANGLING_HARDLINK"})
                continue
            if existing is not None:
                rollback(created)
                rejected.append({"index": idx, "reason": "DUPLICATE"})
                continue
            vfs[full] = {"type": "file", "implicit": False}
            accepted.append("/".join(full))

        elif kind == "dir":
            if existing is not None:
                if existing["type"] == "dir" and existing.get("implicit"):
                    existing["implicit"] = False
                    accepted.append("/".join(full))
                else:
                    rollback(created)
                    rejected.append({"index": idx, "reason": "DUPLICATE"})
            else:
                vfs[full] = {"type": "dir", "implicit": False}
                accepted.append("/".join(full))

        else:  # file
            if existing is not None:
                rollback(created)
                rejected.append({"index": idx, "reason": "DUPLICATE"})
            else:
                vfs[full] = {"type": "file", "implicit": False}
                accepted.append("/".join(full))

    return {"accepted": accepted, "rejected": rejected}
