import re


def eval_stack_dsl(program: list[str]) -> tuple[list[int], dict[str, int], int]:
    integer_pattern = re.compile(r"-?\d+\Z")
    name_pattern = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\Z")
    root = []
    bodies = [root]
    for raw in program:
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        if parts[0] == "LOOP":
            if len(parts) != 2:
                raise ValueError("invalid LOOP")
            body = []
            bodies[-1].append(("LOOP", parts[1], body))
            bodies.append(body)
        elif parts[0] == "END":
            if len(parts) != 1 or len(bodies) == 1:
                raise ValueError("unmatched END")
            bodies.pop()
        else:
            bodies[-1].append(line)
    if len(bodies) != 1:
        raise ValueError("unmatched LOOP")

    stack = []
    regs = {}
    audit = 0
    undo = []
    transactions = []
    missing = object()

    def push(value):
        if transactions:
            undo.append(("push",))
        stack.append(value)

    def pop():
        value = stack.pop()
        if transactions:
            undo.append(("pop", value))
        return value

    def set_reg(name, value):
        old = regs.get(name, missing)
        if transactions:
            undo.append(("reg", name, old))
        regs[name] = value

    def valid_name(name):
        return name_pattern.fullmatch(name) is not None

    def execute(body):
        nonlocal audit
        for node in body:
            if isinstance(node, tuple):
                argument = node[1]
                if integer_pattern.fullmatch(argument):
                    count = int(argument)
                elif valid_name(argument):
                    if argument in regs:
                        count = regs[argument]
                        set_reg(argument, count - 1)
                    else:
                        count = -1
                else:
                    raise ValueError("invalid loop argument")
                if count > 0:
                    for _ in range(count):
                        execute(node[2])
                continue
            parts = node.split()
            op = parts[0]
            if op == "PUSH":
                if len(parts) != 2 or not integer_pattern.fullmatch(parts[1]):
                    raise ValueError("invalid PUSH")
                push(int(parts[1]))
            elif op in ("ADD", "MUL", "SUB", "DIV"):
                if len(parts) != 1 or len(stack) < 2:
                    raise ValueError("invalid arithmetic instruction")
                b = pop()
                a = pop()
                if op == "ADD":
                    push(a + b)
                elif op == "MUL":
                    push(a * b)
                elif op == "SUB":
                    push(b - a if a % 2 != 0 and b % 2 != 0 else a - b)
                elif b == 0:
                    push(a)
                    push(0)
                else:
                    quotient = abs(a) // abs(b)
                    push(-quotient if (a < 0) != (b < 0) else quotient)
            elif op == "STORE":
                if len(parts) != 2 or not valid_name(parts[1]) or not stack:
                    raise ValueError("invalid STORE")
                value = pop()
                set_reg(parts[1], value)
            elif op == "LOAD":
                if len(parts) != 2 or not valid_name(parts[1]):
                    raise ValueError("invalid LOAD")
                name = parts[1]
                if name not in regs:
                    push(-1)
                else:
                    value = regs[name]
                    push(value)
                    set_reg(name, value - 1)
            elif op == "SAVE":
                if len(parts) != 1:
                    raise ValueError("invalid SAVE")
                transactions.append(len(undo))
            elif op == "ROLLBACK":
                if len(parts) != 1 or not transactions:
                    raise ValueError("invalid ROLLBACK")
                marker = transactions.pop()
                for record in reversed(undo[marker:]):
                    if record[0] == "push":
                        stack.pop()
                    elif record[0] == "pop":
                        stack.append(record[1])
                    else:
                        name, old = record[1], record[2]
                        if old is missing:
                            regs.pop(name, None)
                        else:
                            regs[name] = old
                del undo[marker:]
            elif op == "COMMIT":
                if len(parts) != 1 or not transactions:
                    raise ValueError("invalid COMMIT")
                marker = transactions.pop()
                if not transactions:
                    del undo[marker:]
                if stack:
                    top = pop()
                    audit += top if top % 2 != 0 else -top
            else:
                raise ValueError("unknown instruction")

    execute(root)
    if transactions:
        raise ValueError("unclosed transaction")
    return stack, regs, audit
