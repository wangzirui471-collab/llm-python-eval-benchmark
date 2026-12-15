import re


_MISSING = object()
_INT_RE = re.compile(r"^[+-]?[0-9]+$")
_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def eval_stack_dsl(program: list[str]) -> tuple[list[int], dict[str, int], int]:
    lines = []
    for raw in program:
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        lines.append(parts)

    m = len(lines)
    loop_end = {}
    end_loop = {}
    open_loops = []
    for i, parts in enumerate(lines):
        op = parts[0]
        if op == "LOOP":
            open_loops.append(i)
        elif op == "END":
            if not open_loops:
                raise ValueError("unpaired END")
            s = open_loops.pop()
            loop_end[s] = i
            end_loop[i] = s
    if open_loops:
        raise ValueError("unpaired LOOP")

    stack: list[int] = []
    regs: dict[str, int] = {}
    audit = 0
    txns: list[int] = []          # marks into the undo log
    log: list[tuple] = []         # incremental undo log
    loops: list[list] = []        # [body_start, end_index, remaining]

    def _push(v: int) -> None:
        stack.append(v)
        if txns:
            log.append((0, 0))

    def _pop() -> int:
        v = stack.pop()
        if txns:
            log.append((1, v))
        return v

    def _setreg(name: str, v: int) -> None:
        old = regs.get(name, _MISSING)
        if txns:
            log.append((2, name, old))
        regs[name] = v

    def _undo(mark: int) -> None:
        for rec in reversed(log[mark:]):
            kind = rec[0]
            if kind == 0:
                stack.pop()
            elif kind == 1:
                stack.append(rec[1])
            else:
                name, old = rec[1], rec[2]
                if old is _MISSING:
                    del regs[name]
                else:
                    regs[name] = old
        del log[mark:]

    def _need(parts: list[str], cnt: int) -> None:
        if len(parts) != cnt:
            raise ValueError("bad argument count")

    def _read_reg(name: str) -> int:
        if name not in regs:
            return -1
        v = regs[name]
        _setreg(name, v - 1)
        return v

    ip = 0
    while ip < m:
        parts = lines[ip]
        op = parts[0]
        if op == "PUSH":
            _need(parts, 2)
            if not _INT_RE.match(parts[1]):
                raise ValueError("bad integer")
            _push(int(parts[1]))
        elif op in ("ADD", "SUB", "MUL", "DIV"):
            _need(parts, 1)
            if len(stack) < 2:
                raise ValueError("stack underflow")
            b = _pop()
            a = _pop()
            if op == "ADD":
                _push(a + b)
            elif op == "MUL":
                _push(a * b)
            elif op == "SUB":
                _push(b - a if (a & 1) and (b & 1) else a - b)
            else:
                if b == 0:
                    _push(a)
                    _push(0)
                else:
                    q = abs(a) // abs(b)
                    if (a < 0) != (b < 0):
                        q = -q
                    _push(q)
        elif op == "STORE":
            _need(parts, 2)
            if not _NAME_RE.match(parts[1]):
                raise ValueError("bad register name")
            if not stack:
                raise ValueError("stack underflow")
            _setreg(parts[1], _pop())
        elif op == "LOAD":
            _need(parts, 2)
            if not _NAME_RE.match(parts[1]):
                raise ValueError("bad register name")
            name = parts[1]
            if name not in regs:
                _push(-1)
            else:
                _push(_read_reg(name))
        elif op == "SAVE":
            _need(parts, 1)
            txns.append(len(log))
        elif op == "ROLLBACK":
            _need(parts, 1)
            if not txns:
                raise ValueError("no open transaction")
            mark = txns.pop()
            _undo(mark)
            if not txns:
                log.clear()
        elif op == "COMMIT":
            _need(parts, 1)
            if not txns:
                raise ValueError("no open transaction")
            txns.pop()
            if not txns:
                log.clear()
            if stack:
                top = _pop()
                if top & 1:
                    audit += top
                else:
                    audit -= top
        elif op == "LOOP":
            _need(parts, 2)
            arg = parts[1]
            if _INT_RE.match(arg):
                cnt = int(arg)
            elif _NAME_RE.match(arg):
                cnt = _read_reg(arg)
            else:
                raise ValueError("bad loop argument")
            e = loop_end[ip]
            if cnt <= 0:
                ip = e + 1
                continue
            loops.append([ip + 1, e, cnt - 1])
        elif op == "END":
            _need(parts, 1)
            if not loops:
                raise ValueError("unpaired END")
            frame = loops[-1]
            if frame[2] > 0:
                frame[2] -= 1
                ip = frame[0]
                continue
            loops.pop()
        else:
            raise ValueError("unknown instruction")
        ip += 1

    if txns:
        raise ValueError("unclosed transaction")
    return stack, regs, audit
