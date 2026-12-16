from collections import OrderedDict, deque
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import ast
import bisect
import csv
import io
import math
import re
import struct
import zlib


def parse_multiline_logs(lines, max_stack_lines: int = 50, redact_keys: set[str] | None = None) -> list[dict]:
    header_pattern = re.compile(
        r"^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z)\s+(INFO|WARN|ERROR|DEBUG)\s+"
        r"\[([A-Za-z0-9_.-]+)\]\s+(.*)$")
    field_pattern = re.compile(r'(?<!\S)([A-Za-z0-9_.-]+)=("(?:\\.|[^"\\])*"|[^\s]+)')
    limit = max(0, int(max_stack_lines))
    redacted = {key.lower() for key in (redact_keys or set())}
    records = []
    current = None

    def unescape(value):
        result = []
        index = 0
        while index < len(value):
            if value[index] == "\\" and index + 1 < len(value) and value[index + 1] in ('"', "\\"):
                result.append(value[index + 1])
                index += 2
            else:
                result.append(value[index])
                index += 1
        return "".join(result)

    for raw_line in lines:
        line = raw_line.rstrip("\r\n")
        match = header_pattern.match(line)
        if match:
            timestamp, level, logger, message = match.groups()
            fields = {}
            replacements = []
            for field_match in field_pattern.finditer(message):
                key, raw_value = field_match.groups()
                quoted = raw_value.startswith('"') and raw_value.endswith('"')
                value = unescape(raw_value[1:-1]) if quoted else raw_value
                fields[key] = "***" if key.lower() in redacted else value
                if key.lower() in redacted:
                    replacements.append((field_match.start(), field_match.end(), f"{key}=***"))
            for start, end, replacement in reversed(replacements):
                message = message[:start] + replacement + message[end:]
            current = {"ts": timestamp, "level": level, "logger": logger,
                       "message": message, "fields": fields, "stack": [],
                       "truncated": False, "dropped_lines": 0}
            records.append(current)
        elif current is not None:
            if len(current["stack"]) < limit:
                current["stack"].append(line)
            else:
                current["truncated"] = True
                current["dropped_lines"] += 1
    return records
