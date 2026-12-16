import re
from typing import Iterable

_HEADER_RE = re.compile(
    r"^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z)\s+(INFO|WARN|ERROR|DEBUG)\s+\[([A-Za-z0-9_.-]+)\]\s+(.*)$"
)
_KV_RE = re.compile(
    r'(?:(?<=^)|(?<=\s))([A-Za-z0-9_.-]+)=("(?:\\.|[^"\\])*"|\S+)'
)


def parse_multiline_logs(
    lines: Iterable[str],
    max_stack_lines: int = 50,
    redact_keys: set[str] | None = None,
) -> list[dict]:
    redact_lower = {k.lower() for k in redact_keys} if redact_keys else set()
    records: list[dict] = []
    cur: dict | None = None

    for raw_line in lines:
        line = raw_line.rstrip("\r\n")
        m = _HEADER_RE.match(line)
        if m:
            ts, level, logger, raw_msg = m.groups()
            fields: dict[str, str] = {}

            def _repl(match: re.Match) -> str:
                k, raw_v = match.group(1), match.group(2)
                if raw_v.startswith('"') and raw_v.endswith('"') and len(raw_v) >= 2:
                    inner = raw_v[1:-1]
                    val = re.sub(r'\\(["\\])', r"\1", inner)
                else:
                    val = raw_v
                if k.lower() in redact_lower:
                    fields[k] = "***"
                    return f"{k}=***"
                fields[k] = val
                return match.group(0)

            msg = _KV_RE.sub(_repl, raw_msg)
            cur = {
                "ts": ts,
                "level": level,
                "logger": logger,
                "message": msg,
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
                cur["stack"].append(line)
            else:
                cur["truncated"] = True
                cur["dropped_lines"] += 1

    return records
