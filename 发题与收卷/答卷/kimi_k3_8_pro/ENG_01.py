import re
from typing import Iterable


def parse_multiline_logs(lines: Iterable[str], max_stack_lines: int = 50, redact_keys: set[str] | None = None) -> list[dict]:
    header_pattern = re.compile(r"^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z)\s+(INFO|WARN|ERROR|DEBUG)\s+\[([A-Za-z0-9_.-]+)\]\s+(.*)$")
    field_pattern = re.compile(r'(?<!\S)([A-Za-z0-9_.-]+)=("(?:\\.|[^"\\])*"|[^\s"]+)')
    redacted = {key.lower() for key in (redact_keys or set())}
    limit = max(0, int(max_stack_lines))
    result = []
    current = None

    def process_message(message):
        fields = {}
        replacements = []
        for match in field_pattern.finditer(message):
            key = match.group(1)
            raw_value = match.group(2)
            if raw_value.startswith('"'):
                value = re.sub(r'\\(["\\])', r"\1", raw_value[1:-1])
            else:
                value = raw_value
            if key.lower() in redacted:
                fields[key] = "***"
                replacements.append((match.start(), match.end(), key + "=***"))
            else:
                fields[key] = value
        for start, end, replacement in reversed(replacements):
            message = message[:start] + replacement + message[end:]
        return message, fields

    for raw_line in lines:
        line = raw_line.rstrip("\r\n")
        match = header_pattern.match(line)
        if match:
            message, fields = process_message(match.group(4))
            current = {
                "ts": match.group(1),
                "level": match.group(2),
                "logger": match.group(3),
                "message": message,
                "fields": fields,
                "stack": [],
                "truncated": False,
                "dropped_lines": 0,
            }
            result.append(current)
        elif current is not None:
            if len(current["stack"]) < limit:
                current["stack"].append(line)
            else:
                current["truncated"] = True
                current["dropped_lines"] += 1
    return result
