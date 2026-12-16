from copy import deepcopy


class _TemplateError(Exception):
    pass


class _MissingPath(Exception):
    pass


def resolve_template_graph(variables: dict[str, object], max_depth: int = 32) -> dict:
    errors = []
    memo = {}
    resolving = set()
    missing = object()

    def raw_at(path):
        node = variables
        for segment in path:
            node = node[segment]
        return node

    def reference_path(expression):
        node = variables
        path = []
        for segment in expression.split("."):
            if isinstance(node, dict) and segment in node:
                path.append(segment)
                node = node[segment]
            elif isinstance(node, list) and segment.isdigit() and int(segment) < len(node):
                index = int(segment)
                path.append(index)
                node = node[index]
            else:
                raise _MissingPath(expression)
        return tuple(path)

    def split_filters(expression):
        parts = []
        quote = None
        escaped = False
        start = 0
        for index, char in enumerate(expression):
            if quote:
                if escaped:
                    escaped = False
                elif char == "\\":
                    escaped = True
                elif char == quote:
                    quote = None
            elif char in ('"', "'"):
                quote = char
            elif char == "|":
                parts.append(expression[start:index].strip())
                start = index + 1
        parts.append(expression[start:].strip())
        return parts

    def parse_argument(text, filter_name):
        text = text.strip()
        prefix = filter_name + "("
        if not text.startswith(prefix) or not text.endswith(")"):
            raise _TemplateError(f"invalid filter: {filter_name}")
        argument = text[len(prefix):-1].strip()
        if len(argument) < 2 or argument[0] not in ('"', "'") or argument[-1] != argument[0]:
            raise _TemplateError(f"invalid argument for {filter_name}")
        quote = argument[0]
        body = argument[1:-1]
        result = []
        index = 0
        while index < len(body):
            if body[index] == "\\" and index + 1 < len(body) and body[index + 1] in (quote, "\\"):
                result.append(body[index + 1])
                index += 2
            else:
                result.append(body[index])
                index += 1
        return "".join(result)

    def evaluate_expression(expression):
        pieces = split_filters(expression)
        path = pieces[0]
        filters = pieces[1:]
        try:
            value = resolve_at(reference_path(path))
        except _MissingPath:
            if not any(item.strip().startswith("default(") for item in filters):
                raise
            value = missing
        for filter_expression in filters:
            name = filter_expression.strip()
            if name.startswith("default("):
                fallback = parse_argument(name, "default")
                if value is missing or value is None or value == "":
                    value = fallback
                continue
            if value is missing:
                continue
            if name == "upper":
                value = str(value).upper()
            elif name == "lower":
                value = str(value).lower()
            elif name == "trim":
                value = str(value).strip()
            elif name == "int":
                try:
                    value = int(str(value))
                except ValueError as exc:
                    raise _TemplateError("int filter failed") from exc
            elif name == "quote":
                value = '"' + str(value).replace('"', '\\"') + '"'
            elif name.startswith("join("):
                separator = parse_argument(name, "join")
                if not isinstance(value, list):
                    raise _TemplateError("join filter requires a list")
                value = separator.join(str(item) for item in value)
            else:
                raise _TemplateError(f"invalid filter: {name}")
        return deepcopy(value if value is not missing else None)

    def resolve_string(text):
        tokens = []
        text_parts = []
        index = 0
        while index < len(text):
            if text.startswith("\\{{", index):
                text_parts.append("{{")
                index += 3
            elif text.startswith("{{", index):
                if text_parts:
                    tokens.append(("text", "".join(text_parts)))
                    text_parts = []
                end = text.find("}}", index + 2)
                if end < 0:
                    raise _TemplateError("unclosed {{")
                tokens.append(("expr", text[index + 2:end].strip()))
                index = end + 2
            else:
                text_parts.append(text[index])
                index += 1
        if text_parts:
            tokens.append(("text", "".join(text_parts)))
        if len(tokens) == 1 and tokens[0][0] == "expr":
            return evaluate_expression(tokens[0][1])
        output = []
        for kind, value in tokens:
            if kind == "text":
                output.append(value)
            else:
                evaluated = evaluate_expression(value)
                output.append("" if evaluated is None else str(evaluated))
        return "".join(output)

    def safe_resolve(path):
        try:
            return resolve_at(path)
        except (_TemplateError, _MissingPath, ValueError) as exc:
            errors.append(str(exc))
            return None

    def resolve_at(path):
        if path in memo:
            return memo[path]
        if path in resolving:
            raise _TemplateError("cyclic dependency at " + ".".join(map(str, path)))
        if len(resolving) >= max_depth:
            raise _TemplateError("maximum resolution depth exceeded")
        resolving.add(path)
        try:
            raw = raw_at(path)
            if isinstance(raw, dict):
                value = {key: safe_resolve(path + (key,)) for key in raw}
            elif isinstance(raw, list):
                value = [safe_resolve(path + (index,)) for index in range(len(raw))]
            elif isinstance(raw, str):
                value = resolve_string(raw)
            else:
                value = deepcopy(raw)
            memo[path] = value
            return value
        finally:
            resolving.remove(path)

    try:
        resolved = resolve_at(())
    except (_TemplateError, _MissingPath, ValueError) as exc:
        errors.append(str(exc))
        resolved = {}
    return {"ok": not errors, "resolved": resolved, "errors": errors}
