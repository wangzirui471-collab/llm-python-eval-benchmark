import re
from typing import Iterable

_HEADER = re.compile(
    r"^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z)\s+(INFO|WARN|ERROR|DEBUG)\s+"
    r"\[([A-Za-z0-9_.-]+)\]\s+(.*)$"
)
_FIELD = re.compile(r'(?<![^\s])([A-Za-z0-9_.-]+)=("(?:[^"\\]|\\.)*"|[^\s]+)')


def _unescape(s: str) -> str:
    out = []
    i = 0
    n = len(s)
    while i < n:
        ch = s[i]
        if ch == "\\" and i + 1 < n and s[i + 1] in ('"', "\\"):
            out.append(s[i + 1])
            i += 2
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def parse_multiline_logs(
    lines: Iterable[str],
    max_stack_lines: int = 50,
    redact_keys: set[str] | None = None,
) -> list[dict]:
    if max_stack_lines is None or max_stack_lines < 0:
        max_stack_lines = 0

    redact = set()
    if redact_keys:
        redact = {str(k).lower() for k in redact_keys}

    records: list[dict] = []
    cur = None

    for raw in lines:
        body = raw.rstrip("\r\n")
        m = _HEADER.match(body)
        if m:
            ts, level, logger, raw_msg = m.group(1), m.group(2), m.group(3), m.group(4)

            matches = list(_FIELD.finditer(raw_msg))
            fields: dict[str, str] = {}
            for fm in matches:
                key = fm.group(1)
                rawv = fm.group(2)
                if len(rawv) >= 2 and rawv[0] == '"' and rawv[-1] == '"':
                    val = _unescape(rawv[1:-1])
                else:
                    val = rawv
                if key.lower() in redact:
                    val = "***"
                fields[key] = val

            if redact and matches:
                parts = []
                last = 0
                for fm in matches:
                    if fm.group(1).lower() in redact:
                        parts.append(raw_msg[last:fm.start()])
                        parts.append(fm.group(1) + "=***")
                        last = fm.end()
                parts.append(raw_msg[last:])
                message = "".join(parts)
            else:
                message = raw_msg

            cur = {
                "ts": ts,
                "level": level,
                "logger": logger,
                "message": message,
                "fields": fields,
                "stack": [],
                "truncated": False,
                "dropped_lines": 0,
            }
            records.append(cur)
        else:
            if cur is None:
                continue
            if len(cur["stack"]) < max_stack_lines:
                cur["stack"].append(body)
            else:
                cur["truncated"] = True
                cur["dropped_lines"] += 1

    return records
