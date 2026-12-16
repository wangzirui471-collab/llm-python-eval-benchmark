import re

_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_INT_RE = re.compile(r"^-?[0-9]+$")


def eval_stack_dsl(program: list[str]) -> tuple[list[int], dict[str, int], int]:
    lines: list[str] = []
    for raw in program:
        s = raw.strip()
        if not s or s.startswith("#"):
            continue
        lines.append(s)

    loop_end: dict[int, int] = {}
    loop_stack: list[int] = []
    for idx, line in enumerate(lines):
        parts = line.split()
        op = parts[0]
        if op == "LOOP":
            if len(parts) != 2:
                raise ValueError("Invalid LOOP syntax")
            loop_stack.append(idx)
        elif op == "END":
            if len(parts) != 1 or not loop_stack:
                raise ValueError("Unmatched END")
            start_idx = loop_stack.pop()
            loop_end[start_idx] = idx
    if loop_stack:
        raise ValueError("Unmatched LOOP")

    stack: list[int] = []
    regs: dict[str, int] = {}
    audit = 0
    undo_log: list[tuple] = []
    tx_marks: list[int] = []

    def push_val(v: int) -> None:
        stack.append(v)
        if tx_marks:
            undo_log.append(("PUSH",))

    def pop_val() -> int:
        if not stack:
            raise ValueError("Stack underflow")
        v = stack.pop()
        if tx_marks:
            undo_log.append(("POP", v))
        return v

    def set_reg(name: str, val: int) -> None:
        if tx_marks:
            if name in regs:
                undo_log.append(("REG", name, True, regs[name]))
            else:
                undo_log.append(("REG", name, False, 0))
        regs[name] = val

    def read_reg_with_dec(name: str) -> int:
        if name not in regs:
            return -1
        val = regs[name]
        set_reg(name, val - 1)
        return val

    def exec_range(l: int, r: int) -> None:
        nonlocal audit
        i = l
        while i < r:
            parts = lines[i].split()
            op = parts[0]
            if op == "PUSH":
                if len(parts) != 2 or not _INT_RE.match(parts[1]):
                    raise ValueError("Invalid PUSH")
                push_val(int(parts[1]))
            elif op == "ADD":
                if len(parts) != 1 or len(stack) < 2:
                    raise ValueError("Invalid ADD")
                b = pop_val()
                a = pop_val()
                push_val(a + b)
            elif op == "MUL":
                if len(parts) != 1 or len(stack) < 2:
                    raise ValueError("Invalid MUL")
                b = pop_val()
                a = pop_val()
                push_val(a * b)
            elif op == "SUB":
                if len(parts) != 1 or len(stack) < 2:
                    raise ValueError("Invalid SUB")
                b = pop_val()
                a = pop_val()
                if (a & 1) and (b & 1):
                    push_val(b - a)
                else:
                    push_val(a - b)
            elif op == "DIV":
                if len(parts) != 1 or len(stack) < 2:
                    raise ValueError("Invalid DIV")
                b = pop_val()
                a = pop_val()
                if b == 0:
                    push_val(a)
                    push_val(0)
                else:
                    q = abs(a) // abs(b)
                    if (a < 0) ^ (b < 0):
                        q = -q
                    push_val(q)
            elif op == "STORE":
                if len(parts) != 2 or not _IDENT_RE.match(parts[1]) or len(stack) < 1:
                    raise ValueError("Invalid STORE")
                v = pop_val()
                set_reg(parts[1], v)
            elif op == "LOAD":
                if len(parts) != 2 or not _IDENT_RE.match(parts[1]):
                    raise ValueError("Invalid LOAD")
                push_val(read_reg_with_dec(parts[1]))
            elif op == "SAVE":
                if len(parts) != 1:
                    raise ValueError("Invalid SAVE")
                tx_marks.append(len(undo_log))
            elif op == "ROLLBACK":
                if len(parts) != 1 or not tx_marks:
                    raise ValueError("Invalid ROLLBACK")
                mark = tx_marks.pop()
                while len(undo_log) > mark:
                    ev = undo_log.pop()
                    kind = ev[0]
                    if kind == "PUSH":
                        stack.pop()
                    elif kind == "POP":
                        stack.append(ev[1])
                    else:
                        _, name, existed, old_val = ev
                        if existed:
                            regs[name] = old_val
                        else:
                            regs.pop(name, None)
            elif op == "COMMIT":
                if len(parts) != 1 or not tx_marks:
                    raise ValueError("Invalid COMMIT")
                tx_marks.pop()
                if not tx_marks:
                    undo_log.clear()
                if stack:
                    top = pop_val()
                    if top & 1:
                        audit += top
                    else:
                        audit -= top
            elif op == "LOOP":
                end_idx = loop_end[i]
                arg = parts[1]
                if _INT_RE.match(arg):
                    cnt = int(arg)
                elif _IDENT_RE.match(arg):
                    cnt = read_reg_with_dec(arg)
                else:
                    raise ValueError("Invalid LOOP argument")
                for _ in range(max(0, cnt)):
                    exec_range(i + 1, end_idx)
                i = end_idx
            else:
                raise ValueError(f"Unknown instruction: {op}")
            i += 1

    exec_range(0, len(lines))
    if tx_marks:
        raise ValueError("Unclosed SAVE transaction")
    return stack, regs, audit
