import re

_INT_RE = re.compile(r"[+-]?[0-9]+\Z")
_NAME_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\Z")
_PUSHED = (0, None)


def eval_stack_dsl(program: list[str]) -> tuple[list[int], dict[str, int], int]:
    n = len(program)
    prog: list = [None] * n
    for i, raw in enumerate(program):
        parts = raw.split()
        if not parts or parts[0].startswith("#"):
            continue
        prog[i] = parts

    match_end: dict[int, int] = {}
    match_start: dict[int, int] = {}
    open_loops: list[int] = []
    for i in range(n):
        p = prog[i]
        if p is None:
            continue
        op = p[0]
        if op == "LOOP":
            open_loops.append(i)
        elif op == "END":
            if not open_loops:
                raise ValueError("unmatched END")
            j = open_loops.pop()
            match_end[j] = i
            match_start[i] = j
    if open_loops:
        raise ValueError("unmatched LOOP")

    stack: list[int] = []
    regs: dict[str, int] = {}
    audit = 0
    log: list[tuple] = []
    savepoints: list[int] = []
    loops: list[list] = []
    pc = 0
    while pc < n:
        parts = prog[pc]
        if parts is None:
            pc += 1
            continue
        op = parts[0]
        nargs = len(parts) - 1
        if op == "PUSH":
            if nargs != 1:
                raise ValueError("PUSH expects 1 argument")
            tok = parts[1]
            if not _INT_RE.match(tok):
                raise ValueError("bad integer: " + tok)
            stack.append(int(tok))
            if savepoints:
                log.append(_PUSHED)
        elif op == "SAVE":
            if nargs != 0:
                raise ValueError("SAVE expects no arguments")
            savepoints.append(len(log))
        elif op == "COMMIT":
            if nargs != 0:
                raise ValueError("COMMIT expects no arguments")
            if not savepoints:
                raise ValueError("COMMIT without SAVE")
            savepoints.pop()
            if stack:
                top = stack.pop()
                audit += top if top % 2 else -top
                if savepoints:
                    log.append((1, top))
            if not savepoints:
                log.clear()
        elif op == "ROLLBACK":
            if nargs != 0:
                raise ValueError("ROLLBACK expects no arguments")
            if not savepoints:
                raise ValueError("ROLLBACK without SAVE")
            target = savepoints.pop()
            while len(log) > target:
                rec = log.pop()
                kind = rec[0]
                if kind == 0:
                    stack.pop()
                elif kind == 1:
                    stack.append(rec[1])
                elif kind == 2:
                    del regs[rec[1]]
                else:
                    regs[rec[1]] = rec[2]
        elif op == "LOAD":
            if nargs != 1:
                raise ValueError("LOAD expects 1 argument")
            name = parts[1]
            if not _NAME_RE.match(name):
                raise ValueError("bad register name: " + name)
            if name in regs:
                val = regs[name]
                stack.append(val)
                if savepoints:
                    log.append(_PUSHED)
                    log.append((3, name, val))
                regs[name] = val - 1
            else:
                stack.append(-1)
                if savepoints:
                    log.append(_PUSHED)
        elif op == "STORE":
            if nargs != 1:
                raise ValueError("STORE expects 1 argument")
            name = parts[1]
            if not _NAME_RE.match(name):
                raise ValueError("bad register name: " + name)
            if not stack:
                raise ValueError("STORE on empty stack")
            val = stack.pop()
            if savepoints:
                log.append((1, val))
                log.append((2, name) if name not in regs else (3, name, regs[name]))
            regs[name] = val
        elif op == "END":
            if nargs != 0:
                raise ValueError("END expects no arguments")
            if not loops:
                raise ValueError("END without LOOP")
            frame = loops[-1]
            if frame[1] > 1:
                frame[1] -= 1
                pc = match_start[pc] + 1
                continue
            loops.pop()
        elif op == "LOOP":
            if nargs != 1:
                raise ValueError("LOOP expects 1 argument")
            arg = parts[1]
            if _INT_RE.match(arg):
                count = int(arg)
            elif _NAME_RE.match(arg):
                if arg in regs:
                    count = regs[arg]
                    if savepoints:
                        log.append((3, arg, count))
                    regs[arg] = count - 1
                else:
                    count = -1
            else:
                raise ValueError("bad LOOP argument: " + arg)
            end = match_end[pc]
            if count <= 0:
                pc = end + 1
                continue
            loops.append([end, count])
        elif op == "ADD" or op == "MUL" or op == "SUB" or op == "DIV":
            if nargs != 0:
                raise ValueError(op + " expects no arguments")
            if len(stack) < 2:
                raise ValueError(op + " on insufficient stack")
            b = stack.pop()
            a = stack.pop()
            if savepoints:
                log.append((1, b))
                log.append((1, a))
            if op == "ADD":
                stack.append(a + b)
                pushed = 1
            elif op == "MUL":
                stack.append(a * b)
                pushed = 1
            elif op == "SUB":
                stack.append(b - a if (a % 2 != 0 and b % 2 != 0) else a - b)
                pushed = 1
            elif b == 0:
                stack.append(a)
                stack.append(0)
                pushed = 2
            else:
                q = abs(a) // abs(b)
                if (a < 0) != (b < 0):
                    q = -q
                stack.append(q)
                pushed = 1
            if savepoints:
                for _ in range(pushed):
                    log.append(_PUSHED)
        else:
            raise ValueError("unknown instruction: " + op)
        pc += 1

    if savepoints:
        raise ValueError("unclosed SAVE at program end")
    return stack, regs, audit
