import re


def validate_archive_manifest(entries: list[dict]) -> dict:
    valid_kinds = {"file", "dir", "symlink", "hardlink"}
    nodes = {}
    accepted = []
    rejected = []

    class Reject(Exception):
        def __init__(self, reason):
            self.reason = reason

    def syntax(value):
        if (
            not isinstance(value, str)
            or value == ""
            or "\x00" in value
            or "\\" in value
            or value.startswith("/")
            or re.match(r"^[A-Za-z]:", value)
        ):
            raise Reject("INVALID_PATH")
        parts = []
        for part in value.split("/"):
            if part == "" or part == ".":
                continue
            if part == "..":
                raise Reject("PATH_TRAVERSAL")
            parts.append(part)
        if not parts:
            raise Reject("INVALID_PATH")
        return tuple(parts)

    def resolve(parts, create_implicit, implicit_created, allow_file_leaf=False):
        current = ()
        rest = list(parts)
        hops = 0
        while rest:
            part = rest.pop(0)
            if part == "" or part == ".":
                continue
            nxt = current + (part,)
            node = nodes.get(nxt)
            is_leaf = not rest
            if node is None:
                if create_implicit:
                    nodes[nxt] = {"kind": "dir", "implicit": True}
                    implicit_created.append(nxt)
                current = nxt
            elif node["kind"] == "symlink":
                hops += 1
                if hops > 40:
                    raise Reject("SYMLINK_LOOP")
                rest = list(node["target"]) + rest
                current = ()
            elif node["kind"] == "file":
                if is_leaf and allow_file_leaf:
                    current = nxt
                else:
                    raise Reject("NOT_A_DIRECTORY")
            else:
                current = nxt
        return current

    for index, entry in enumerate(entries):
        kind = entry.get("kind")
        if kind not in valid_kinds:
            raise ValueError("invalid entry kind")
        implicit_created = []
        try:
            parts = syntax(entry.get("path"))
            name = parts[-1]
            parent = resolve(parts[:-1], True, implicit_created)
            full = parent + (name,)
            existing = nodes.get(full)
            if existing is not None and not (
                kind == "dir"
                and existing["kind"] == "dir"
                and existing.get("implicit")
            ):
                raise Reject("DUPLICATE")

            if kind == "symlink":
                target = entry.get("target")
                if (
                    not isinstance(target, str)
                    or target == ""
                    or "\x00" in target
                    or "\\" in target
                    or target.startswith("/")
                    or re.match(r"^[A-Za-z]:", target)
                ):
                    raise Reject("SYMLINK_ESCAPE")
                base = list(parent)
                for part in target.split("/"):
                    if part == "" or part == ".":
                        continue
                    if part == "..":
                        if not base:
                            raise Reject("SYMLINK_ESCAPE")
                        base.pop()
                    else:
                        base.append(part)
                nodes[full] = {
                    "kind": "symlink",
                    "implicit": False,
                    "target": tuple(base),
                }
            elif kind == "hardlink":
                try:
                    target_parts = syntax(entry.get("target"))
                    target_full = resolve(target_parts, False, [], True)
                except Reject:
                    raise Reject("DANGLING_HARDLINK")
                target_node = nodes.get(target_full)
                if target_node is None or target_node["kind"] != "file":
                    raise Reject("DANGLING_HARDLINK")
                nodes[full] = {"kind": "file", "implicit": False}
            elif kind == "dir":
                if existing is not None:
                    existing["implicit"] = False
                else:
                    nodes[full] = {"kind": "dir", "implicit": False}
            else:
                nodes[full] = {"kind": "file", "implicit": False}

            accepted.append("/".join(full))
        except Reject as error:
            for created in implicit_created:
                if nodes.get(created, {}).get("implicit"):
                    del nodes[created]
            rejected.append({"index": index, "reason": error.reason})

    return {"accepted": accepted, "rejected": rejected}
