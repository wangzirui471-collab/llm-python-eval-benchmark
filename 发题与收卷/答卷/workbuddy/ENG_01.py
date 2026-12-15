import re
from typing import Iterable

_HEADER_RE = re.compile(
    r"^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z)\s+"
    r"(INFO|WARN|ERROR|DEBUG)\s+"
    r"\[([A-Za-z0-9_.-]+)\]\s+"
    r"(.*)$"
)

# A field key starts at the beginning of the message or right after whitespace.
# Value is either a double-quoted token (with \" and \\ escapes) or a run of
# non-whitespace characters.
_FIELD_RE = re.compile(r'(?<!\S)([A-Za-z0-9_.-]+)=("(?:[^"\\]|\\.)*"|\S*)')
_ESCAPE_RE = re.compile(r'\\(["\\])')


def _decode_value(raw: str) -> str:
    if len(raw) >= 2 and raw[0] == '"' and raw[-1] == '"':
        inner = raw[1:-1]
        return _ESCAPE_RE.sub(r"\1", inner)
    return raw


def parse_multiline_logs(
    lines: Iterable[str],
    max_stack_lines: int = 50,
    redact_keys: set[str] | None = None,
) -> list[dict]:
    results: list[dict] = []
    current: dict | None = None
    max_stack_lines = max(0, int(max_stack_lines))
    redact_lower = {str(k).lower() for k in redact_keys} if redact_keys else None

    for raw_line in lines:
        line = raw_line.rstrip("\r\n")
        m = _HEADER_RE.match(line)
        if m is None:
            # Continuation line: ignore until the first valid header appeared.
            if current is None:
                continue
            stack = current["stack"]
            if len(stack) < max_stack_lines:
                stack.append(line)
            else:
                current["dropped_lines"] += 1
                current["truncated"] = True
            continue

        # A fresh header finalizes the previous record.
        if current is not None:
            results.append(current)

        ts, level, logger, raw_msg = m.group(1), m.group(2), m.group(3), m.group(4)
        fields: dict[str, str] = {}

        def repl(fm):
            key = fm.group(1)
            raw_val = fm.group(2)
            value = _decode_value(raw_val)
            if redact_lower is not None and key.lower() in redact_lower:
                fields[key] = "***"
                return key + "=***"
            fields[key] = value
            return fm.group(0)

        message = _FIELD_RE.sub(repl, raw_msg)
        current = {
            "ts": ts,
            "level": level,
            "logger": logger,
            "message": message,
            "fields": fields,
            "stack": [],
            "truncated": False,
            "dropped_lines": 0,
        }

    if current is not None:
        results.append(current)
    return results
