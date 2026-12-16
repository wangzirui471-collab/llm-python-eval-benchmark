import asyncio
from collections import deque
from concurrent.futures import ThreadPoolExecutor
import heapq
import re
import socket
import struct
import threading
import weakref


def validate_archive_manifest(entries: list[dict]) -> dict:
    nodes = {}  # path tuple -> node dict
    accepted = []
    rejected = []

    def syntax(path):
        if not isinstance(path, str) or not path or "\x00" in path or "\\" in path:
            return None, "INVALID_PATH"
        if path.startswith("/") or re.match(r"^[A-Za-z]:", path):
            return None, "INVALID_PATH"
        raw_parts = path.split("/")
        if ".." in raw_parts:
            return None, "PATH_TRAVERSAL"
        parts = tuple(part for part in raw_parts if part not in ("", "."))
        if not parts:
            return None, "INVALID_PATH"
        return parts, None

    def resolve(parts):
        tokens = deque(parts)
        current = []
        jumps = 0
        while tokens:
            token = tokens.popleft()
            candidate = tuple(current + [token])
            node = nodes.get(candidate)
            if node is not None and node["kind"] == "symlink":
                jumps += 1
                if jumps > 40:
                    return None, "SYMLINK_LOOP"
                target = node["target"]
                tokens = deque(target) + tokens
                current = []
                continue
            if node is not None and node["kind"] == "file":
                if tokens:
                    return None, "NOT_A_DIRECTORY"
                return candidate, None
            current.append(token)
        return tuple(current), None

    for index, entry in enumerate(entries):
        kind = entry.get("kind")
        if kind not in ("file", "dir", "symlink", "hardlink"):
            raise ValueError("invalid entry kind")
        parts, reason = syntax(entry.get("path"))
        if reason:
            rejected.append({"index": index, "reason": reason})
            continue
        if len(parts) == 1:
            parent = ()
        else:
            parent, reason = resolve(parts[:-1])
            if reason:
                rejected.append({"index": index, "reason": reason})
                continue
        final_path = parent + (parts[-1],)
        existing = nodes.get(final_path)
        if existing is not None:
            if not (kind == "dir" and existing["kind"] == "dir" and existing["implicit"]):
                rejected.append({"index": index, "reason": "DUPLICATE"})
                continue
        new_node = None
        if kind == "symlink":
            target = entry.get("target")
            if not isinstance(target, str) or not target or "\x00" in target or "\\" in target:
                rejected.append({"index": index, "reason": "SYMLINK_ESCAPE"})
                continue
            if target.startswith("/") or re.match(r"^[A-Za-z]:", target):
                rejected.append({"index": index, "reason": "SYMLINK_ESCAPE"})
                continue
            normalized = list(parent)
            escaped = False
            for part in target.split("/"):
                if part in ("", "."):
                    continue
                if part == "..":
                    if not normalized:
                        escaped = True
                        break
                    normalized.pop()
                else:
                    normalized.append(part)
            if escaped:
                rejected.append({"index": index, "reason": "SYMLINK_ESCAPE"})
                continue
            new_node = {"kind": "symlink", "target": tuple(normalized), "implicit": False}
        elif kind == "hardlink":
            target_parts, target_reason = syntax(entry.get("target"))
            if target_reason:
                rejected.append({"index": index, "reason": "DANGLING_HARDLINK"})
                continue
            target_path, target_reason = resolve(target_parts)
            target_node = nodes.get(target_path) if target_path is not None else None
            if target_reason or target_node is None or target_node["kind"] != "file":
                rejected.append({"index": index, "reason": "DANGLING_HARDLINK"})
                continue
            new_node = {"kind": "file", "implicit": False}
        elif kind == "dir":
            new_node = {"kind": "dir", "implicit": False}
        else:
            new_node = {"kind": "file", "implicit": False}
        # Commit only after every check succeeds; implicit parents therefore
        # cannot leak from rejected entries.
        for length in range(1, len(parent)):
            path = parent[:length]
            if path not in nodes:
                nodes[path] = {"kind": "dir", "implicit": True}
        nodes[final_path] = new_node
        accepted.append("/".join(final_path))
    return {"accepted": accepted, "rejected": rejected}
