import re
from copy import deepcopy


class _ValueParser:
    def __init__(self, text):
        self.text = text
        self.position = 0

    def skip_space(self):
        while self.position < len(self.text) and self.text[self.position].isspace():
            self.position += 1

    def parse(self):
        value = self.parse_value()
        self.skip_space()
        if self.position != len(self.text):
            raise ValueError("unexpected characters after value")
        return value

    def parse_value(self):
        self.skip_space()
        if self.position >= len(self.text):
            raise ValueError("missing value")
        char = self.text[self.position]
        if char == '"':
            return self.parse_double_string()
        if char == "'":
            return self.parse_literal_string()
        if char == "[":
            return self.parse_array()
        remaining = self.text[self.position:]
        for token, value in (("true", True), ("false", False)):
            if remaining.startswith(token) and not re.match(r"[A-Za-z0-9_+-]", remaining[len(token):len(token) + 1] or " "):
                self.position += len(token)
                return value
        match = re.match(r"[+-]?\d(?:_?\d)*\.\d(?:_?\d)*", remaining)
        if match:
            token = match.group(0)
            self.position += len(token)
            return float(token.replace("_", ""))
        match = re.match(r"[+-]?\d(?:_?\d)*", remaining)
        if match:
            token = match.group(0)
            self.position += len(token)
            return int(token.replace("_", ""))
        raise ValueError("invalid value")

    def parse_double_string(self):
        self.position += 1
        output = []
        escapes = {'"': '"', "\\": "\\", "n": "\n", "t": "\t"}
        while self.position < len(self.text):
            char = self.text[self.position]
            self.position += 1
            if char == '"':
                return "".join(output)
            if char == "\\":
                if self.position >= len(self.text) or self.text[self.position] not in escapes:
                    raise ValueError("invalid string escape")
                output.append(escapes[self.text[self.position]])
                self.position += 1
            else:
                output.append(char)
        raise ValueError("unclosed string")

    def parse_literal_string(self):
        self.position += 1
        end = self.text.find("'", self.position)
        if end < 0:
            raise ValueError("unclosed literal string")
        value = self.text[self.position:end]
        self.position = end + 1
        return value

    def parse_array(self):
        self.position += 1
        result = []
        self.skip_space()
        if self.position < len(self.text) and self.text[self.position] == "]":
            self.position += 1
            return result
        while True:
            result.append(self.parse_value())
            self.skip_space()
            if self.position >= len(self.text):
                raise ValueError("unclosed array")
            char = self.text[self.position]
            self.position += 1
            if char == "]":
                return result
            if char != ",":
                raise ValueError("expected comma in array")
            self.skip_space()
            if self.position < len(self.text) and self.text[self.position] == "]":
                self.position += 1
                return result


def _strip_comment(line):
    quote = None
    escaped = False
    for index, char in enumerate(line):
        if quote == '"':
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                quote = None
        elif quote == "'":
            if char == "'":
                quote = None
        elif char in ('"', "'"):
            quote = char
        elif char == "#":
            return line[:index]
    return line


def validate_toml_schema(config_text: str, schema: dict[str, dict]) -> dict:
    data = {}
    errors = []
    declared_sections = set()
    current = data
    for line_number, raw_line in enumerate(config_text.splitlines(), 1):
        line = _strip_comment(raw_line).strip()
        if not line:
            continue
        if line.startswith("["):
            if not line.endswith("]") or line.count("[") != 1 or line.count("]") != 1:
                errors.append(f"line {line_number}: invalid section header")
                current = None
                continue
            name = line[1:-1].strip()
            segments = [segment.strip() for segment in name.split(".")]
            if not name or any(not segment for segment in segments):
                errors.append(f"line {line_number}: empty section segment")
                current = None
                continue
            section_key = tuple(segments)
            if section_key in declared_sections:
                errors.append(f"line {line_number}: duplicate section {name}")
                current = None
                continue
            node = data
            valid = True
            for segment in segments:
                if segment in node and not isinstance(node[segment], dict):
                    errors.append(f"line {line_number}: section {name} conflicts with a scalar")
                    valid = False
                    break
                node = node.setdefault(segment, {})
            if valid:
                declared_sections.add(section_key)
                current = node
            else:
                current = None
            continue
        if current is None:
            continue
        if "=" not in line:
            errors.append(f"line {line_number}: expected key = value")
            continue
        key, raw_value = line.split("=", 1)
        key = key.strip()
        if not key:
            errors.append(f"line {line_number}: empty key")
            continue
        if key in current:
            errors.append(f"line {line_number}: duplicate key {key}")
            continue
        try:
            value = _ValueParser(raw_value.strip()).parse()
        except ValueError as exc:
            errors.append(f"line {line_number}: {exc}")
            continue
        current[key] = value

    missing = object()
    def get_path(path):
        node = data
        for segment in path.split("."):
            if not isinstance(node, dict) or segment not in node:
                return missing
            node = node[segment]
        return node

    def set_path(path, value):
        node = data
        segments = path.split(".")
        for segment in segments[:-1]:
            if segment in node and not isinstance(node[segment], dict):
                return False
            node = node.setdefault(segment, {})
        node[segments[-1]] = deepcopy(value)
        return True

    type_checks = {
        "str": lambda value: type(value) is str,
        "int": lambda value: type(value) is int,
        "float": lambda value: type(value) is float,
        "bool": lambda value: type(value) is bool,
        "list": lambda value: type(value) is list,
    }
    for path, constraints in schema.items():
        value = get_path(path)
        if value is missing:
            if "default" in constraints:
                if not set_path(path, constraints["default"]):
                    errors.append(f"{path}: cannot write default beneath a scalar")
                    continue
                value = get_path(path)
            elif constraints.get("required", False):
                errors.append(f"{path}: required value is missing")
                continue
            else:
                continue
        expected_type = constraints.get("type")
        if expected_type in type_checks and not type_checks[expected_type](value):
            errors.append(f"{path}: expected {expected_type}")
            continue
        comparable = value if expected_type in ("int", "float") else (len(value) if expected_type in ("str", "list") else None)
        if comparable is not None and "min" in constraints and comparable < constraints["min"]:
            errors.append(f"{path}: below minimum")
        if comparable is not None and "max" in constraints and comparable > constraints["max"]:
            errors.append(f"{path}: above maximum")
        if "choices" in constraints and value not in constraints["choices"]:
            errors.append(f"{path}: value is not in choices")

    unknown = []
    def collect_unknown(node, prefix=""):
        for key, value in node.items():
            path = f"{prefix}.{key}" if prefix else str(key)
            if isinstance(value, dict):
                collect_unknown(value, path)
            elif path not in schema:
                unknown.append(path)
    collect_unknown(data)
    return {"valid": not errors, "data": data, "errors": errors, "unknown_keys": sorted(unknown)}
