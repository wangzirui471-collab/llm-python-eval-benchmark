import re
from typing import Iterable


_HEAD = re.compile(
    r"^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z)\s+(INFO|WARN|ERROR|DEBUG)\s+\[([A-Za-z0-9_.-]+)\]\s+(.*)$"
)
_FIELD = re.compile(r'(?<![^\s])([A-Za-z0-9_.-]+)=("(?:[^"\\]|\\.)*"|[^\s]*)')


def parse_multiline_logs(
    lines: Iterable[str],
    max_stack_lines: int = 50,
    redact_keys: set[str] | None = None,
) -> list[dict]:
    cap = max(0, int(max_stack_lines))
    sensitive = {str(k).lower() for k in (redact_keys or set())}
    out: list[dict] = []
    current: dict | None = None

    for raw in lines:
        line = str(raw).rstrip("\r\n")
        m = _HEAD.match(line)
        if m:
            ts, level, logger, raw_msg = m.group(1), m.group(2), m.group(3), m.group(4)
            fields: dict[str, str] = {}
            replacements = []
            for fm in _FIELD.finditer(raw_msg):
                key, raw_val = fm.group(1), fm.group(2)
                if raw_val.startswith('"') and raw_val.endswith('"') and len(raw_val) >= 2:
                    inner = raw_val[1:-1]
                    val = inner.replace('\\"', '"').replace('\\\\', '\\')
                else:
                    val = raw_val
                if key.lower() in sensitive:
                    fields[key] = "***"
                    replacements.append((fm.start(), fm.end(), key))
                else:
                    fields[key] = val
            message = raw_msg
            for start, end, key in reversed(replacements):
                message = message[:start] + key + "=***" + message[end:]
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
            out.append(current)
        elif current is not None:
            if len(current["stack"]) < cap:
                current["stack"].append(line)
            else:
                current["truncated"] = True
                current["dropped_lines"] += 1
    return out
