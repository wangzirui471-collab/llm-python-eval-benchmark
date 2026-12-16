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


def validate_toml_schema(config_text: str, schema: dict[str, dict]) -> dict:
    errors = []
    data = {}
    declared_sections = set()

    def strip_comment(line):
        quote = None
        escaped = False
        for index, char in enumerate(line):
            if escaped:
                escaped = False
                continue
            if quote == '"' and char == "\\":
                escaped = True
                continue
            if quote:
                if char == quote:
                    quote = None
            elif char in ('"', "'"):
                quote = char
            elif char == "#":
                return line[:index]
        return line

    class ValueParser:
        def __init__(self, text):
            self.text = text
            self.pos = 0

        def skip(self):
            while self.pos < len(self.text) and self.text[self.pos].isspace():
                self.pos += 1

        def parse(self):
            self.skip()
            value = self.value()
            self.skip()
            if self.pos != len(self.text):
                raise ValueError("trailing characters")
            return value

        def value(self):
            self.skip()
            if self.pos >= len(self.text):
                raise ValueError("missing value")
            char = self.text[self.pos]
            if char in ('"', "'"):
                return self.string()
            if char == "[":
                return self.array()
            start = self.pos
            while self.pos < len(self.text) and self.text[self.pos] not in ",]":
                self.pos += 1
            token = self.text[start:self.pos].strip()
            if token == "true":
                return True
            if token == "false":
                return False
            if re.fullmatch(r"[+-]?\d(?:_?\d)*", token):
                return int(token.replace("_", ""))
            if re.fullmatch(r"[+-]?(?:\d(?:_?\d)*\.\d(?:_?\d)*|\d(?:_?\d)*\.)", token):
                return float(token.replace("_", ""))
            raise ValueError("illegal value")

        def string(self):
            quote = self.text[self.pos]
            self.pos += 1
            result = []
            escapes = {'"': '"', "\\": "\\", "n": "\n", "t": "\t"}
            while self.pos < len(self.text):
                char = self.text[self.pos]
                self.pos += 1
                if char == quote:
                    return "".join(result)
                if quote == '"' and char == "\\":
                    if self.pos >= len(self.text):
                        raise ValueError("unclosed string")
                    following = self.text[self.pos]
                    self.pos += 1
                    result.append(escapes.get(following, "\\" + following))
                else:
                    result.append(char)
            raise ValueError("unclosed string")

        def array(self):
            self.pos += 1
            result = []
            self.skip()
            if self.pos < len(self.text) and self.text[self.pos] == "]":
                self.pos += 1
                return result
            while True:
                result.append(self.value())
                self.skip()
                if self.pos >= len(self.text):
                    raise ValueError("unclosed array")
                char = self.text[self.pos]
                self.pos += 1
                if char == "]":
                    return result
                if char != ",":
                    raise ValueError("expected comma")
                self.skip()
                if self.pos < len(self.text) and self.text[self.pos] == "]":
                    self.pos += 1
                    return result

    def ensure_section(path):
        current = data
        for part in path:
            if part not in current:
                current[part] = {}
            elif not isinstance(current[part], dict):
                raise ValueError("section overlaps scalar")
            current = current[part]
        return current

    current_section = data
    for line_number, raw_line in enumerate(config_text.splitlines(), 1):
        line = strip_comment(raw_line).strip()
        if not line:
            continue
        try:
            if line.startswith("["):
                if not line.endswith("]") or line.startswith("[["):
                    raise ValueError("invalid section header")
                parts = [part.strip() for part in line[1:-1].split(".")]
                if not parts or any(not part for part in parts):
                    raise ValueError("empty section component")
                section_path = tuple(parts)
                if section_path in declared_sections:
                    raise ValueError("duplicate section")
                current_section = ensure_section(parts)
                declared_sections.add(section_path)
                continue
            if "=" not in line:
                raise ValueError("expected key = value")
            key, raw_value = line.split("=", 1)
            key = key.strip()
            if not key or any(char.isspace() for char in key):
                raise ValueError("invalid key")
            # The active section is the most recently declared one.  Recover it
            # by scanning declarations is unnecessary; track it separately.
            value = ValueParser(raw_value.strip()).parse()
            target = current_section
            if key in target:
                raise ValueError("duplicate key")
            target[key] = value
        except (ValueError, TypeError) as exc:
            errors.append(f"line {line_number}: {exc}")

    def type_matches(value, expected):
        if expected == "str":
            return isinstance(value, str)
        if expected == "int":
            return isinstance(value, int) and not isinstance(value, bool)
        if expected == "float":
            return isinstance(value, float)
        if expected == "bool":
            return isinstance(value, bool)
        if expected == "list":
            return isinstance(value, list)
        return True

    for path, rules in schema.items():
        parts = path.split(".")
        parent = data
        missing_path = False
        for part in parts[:-1]:
            if part not in parent:
                if "default" in rules or rules.get("required", False):
                    parent[part] = {}
                else:
                    missing_path = True
                    break
            if not isinstance(parent[part], dict):
                errors.append(f"{path}: parent is not a table")
                missing_path = True
                break
            parent = parent[part]
        if missing_path:
            continue
        leaf = parts[-1]
        if leaf not in parent:
            if "default" in rules:
                parent[leaf] = deepcopy(rules["default"])
            elif rules.get("required", False):
                errors.append(f"{path}: required key missing")
                continue
            else:
                continue
        value = parent[leaf]
        expected = rules.get("type")
        if expected and not type_matches(value, expected):
            errors.append(f"{path}: expected {expected}")
            continue
        if "min" in rules:
            try:
                if len(value) < rules["min"] if isinstance(value, (str, list)) else value < rules["min"]:
                    errors.append(f"{path}: below minimum")
            except TypeError:
                errors.append(f"{path}: invalid minimum")
        if "max" in rules:
            try:
                if len(value) > rules["max"] if isinstance(value, (str, list)) else value > rules["max"]:
                    errors.append(f"{path}: above maximum")
            except TypeError:
                errors.append(f"{path}: invalid maximum")
        if "choices" in rules and value not in rules["choices"]:
            errors.append(f"{path}: value not in choices")

    unknown = []

    def collect_unknown(value, prefix=""):
        if isinstance(value, dict):
            for key, child in value.items():
                child_path = f"{prefix}.{key}" if prefix else str(key)
                collect_unknown(child, child_path)
        else:
            if prefix not in schema:
                unknown.append(prefix)

    collect_unknown(data)
    return {"valid": not errors, "data": data, "errors": errors,
            "unknown_keys": sorted(unknown)}
