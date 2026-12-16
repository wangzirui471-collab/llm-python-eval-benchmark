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


def resolve_template_graph(variables: dict[str, object], max_depth: int = 32) -> dict:
    missing = object()
    errors = []
    memo = {}
    visiting = set()

    def split_pipeline(expression):
        parts = []
        start = 0
        quote = None
        escaped = False
        depth = 0
        for index, char in enumerate(expression):
            if escaped:
                escaped = False
                continue
            if quote:
                if char == "\\":
                    escaped = True
                elif char == quote:
                    quote = None
                continue
            if char in ('"', "'"):
                quote = char
            elif char == "(":
                depth += 1
            elif char == ")":
                depth -= 1
            elif char == "|" and depth == 0:
                parts.append(expression[start:index].strip())
                start = index + 1
        parts.append(expression[start:].strip())
        return parts

    def parse_argument(text):
        try:
            value = ast.literal_eval(text)
        except (ValueError, SyntaxError):
            raise ValueError("invalid filter argument")
        if not isinstance(value, str):
            raise ValueError("filter argument must be a string")
        return value

    def lookup(path):
        if not path:
            return missing
        current = variables
        for part in path.split("."):
            if isinstance(current, dict) and part in current:
                current = current[part]
            elif isinstance(current, list) and part.isdigit() and int(part) < len(current):
                current = current[int(part)]
            else:
                return missing
        return current

    def resolve_path(path, depth):
        if path in memo:
            return deepcopy(memo[path])
        if path in visiting:
            errors.append(f"cyclic dependency at {path}")
            return None
        if depth > max_depth:
            errors.append(f"maximum depth exceeded at {path}")
            return None
        raw = lookup(path)
        if raw is missing:
            errors.append(f"unknown path: {path}")
            return None
        visiting.add(path)
        value = resolve_value(raw, path, depth)
        visiting.remove(path)
        memo[path] = value
        return deepcopy(value)

    def apply_filter(value, filter_text, was_missing):
        name, _, argument = filter_text.partition("(")
        name = name.strip()
        if name in ("upper", "lower", "trim", "int", "quote") and argument == "":
            if name == "upper":
                return str(value).upper()
            if name == "lower":
                return str(value).lower()
            if name == "trim":
                return str(value).strip()
            if name == "int":
                return int(value)
            return '"' + str(value).replace('"', '\\"') + '"'
        if name in ("join", "default") and argument.endswith(")"):
            arg = parse_argument(argument[:-1].strip())
            if name == "default":
                return arg if was_missing or value is None or value == "" else value
            if not isinstance(value, list):
                errors.append("join requires a list")
                return None
            return arg.join(str(item) for item in value)
        raise ValueError(f"invalid filter: {filter_text}")

    def evaluate_expression(expression, depth):
        pipeline = split_pipeline(expression)
        path = pipeline[0]
        raw = lookup(path)
        was_missing = raw is missing
        if was_missing:
            if not any(item.split("(", 1)[0].strip() == "default" for item in pipeline[1:]):
                errors.append(f"unknown path: {path}")
                return None
            value = None
        else:
            value = resolve_path(path, depth + 1)
        for filter_text in pipeline[1:]:
            try:
                value = apply_filter(value, filter_text, was_missing)
            except (ValueError, TypeError) as exc:
                errors.append(f"{path}: {exc}")
                return None
        return value

    def resolve_string(text, prefix, depth):
        result = []
        index = 0
        whole_expression = None
        has_whole_expression = False
        while index < len(text):
            if text.startswith("\\{{", index):
                result.append("{{")
                index += 3
                continue
            if text.startswith("{{", index):
                end = text.find("}}", index + 2)
                if end < 0:
                    errors.append(f"unclosed interpolation in {prefix}")
                    return None
                expression = text[index + 2:end].strip()
                value = evaluate_expression(expression, depth)
                if index == 0 and end + 2 == len(text):
                    whole_expression = value
                    has_whole_expression = True
                else:
                    result.append("" if value is None else str(value))
                index = end + 2
            else:
                result.append(text[index])
                index += 1
        return deepcopy(whole_expression) if has_whole_expression else "".join(result)

    def resolve_value(value, path, depth):
        if isinstance(value, dict):
            return {key: resolve_value(item, f"{path}.{key}", depth + 1)
                    for key, item in value.items()}
        if isinstance(value, list):
            return [resolve_value(item, f"{path}.{index}", depth + 1)
                    for index, item in enumerate(value)]
        if isinstance(value, str):
            return resolve_string(value, path, depth)
        return deepcopy(value)

    resolved = {key: resolve_path(key, 0) for key in variables}
    return {"ok": not errors, "resolved": resolved, "errors": errors}
