import re

_IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_INT = re.compile(r"^[+-]?[0-9]+$")


def _trunc_div(a, b):
    q = abs(a) // abs(b)
    if (a < 0) != (b < 0):
        q = -q
    return q


def eval_stack_dsl(program: list[str]) -> tuple[list[int], dict[str, int], int]:
    tokens = []
    for raw in program:
        line = raw.strip()
        if not line or line.startswith("#"):
            tokens.append(None)
        else:
            tokens.append(line.split())

    # 结构预检：LOOP / END 必须严格配对（跳过循环体时也要保证）
    match_end = {}
    pending = []
    for i, parts in enumerate(tokens):
        if parts is None:
            continue
        head = parts[0]
        if head == "LOOP":
            pending.append(i)
        elif head == "END":
            if not pending:
                raise ValueError("多余的 END 指令")
            match_end[pending.pop()] = i
    if pending:
        raise ValueError("存在未配对的 LOOP 指令")

    stack = []
    regs = {}
    audit = 0
    frames = []       # 每层事务：[SAVE 时的栈长度, 撤销日志]
    loop_frames = []  # 循环控制：[LOOP 位置, 剩余次数]

    def pop():
        idx = len(stack) - 1
        val = stack.pop()
        if frames:
            frames[-1][1].append((0, idx, val))
        return val

    def set_reg(name, value):
        if frames:
            old = regs.get(name, None)
            frames[-1][1].append((1, name, old))
        regs[name] = value

    def read_reg(name):
        if name not in regs:
            return -1
        val = regs[name]
        set_reg(name, val - 1)
        return val

    n = len(tokens)
    pc = 0
    while pc < n:
        parts = tokens[pc]
        if parts is None:
            pc += 1
            continue
        head = parts[0]
        argc = len(parts) - 1

        if head == "PUSH":
            if argc != 1 or not _INT.match(parts[1]):
                raise ValueError("PUSH 参数错误")
            stack.append(int(parts[1]))
            pc += 1

        elif head == "ADD" or head == "SUB" or head == "MUL" or head == "DIV":
            if argc != 0:
                raise ValueError(head + " 不接受参数")
            if len(stack) < 2:
                raise ValueError(head + " 执行时栈内元素不足")
            b = pop()
            a = pop()
            if head == "ADD":
                stack.append(a + b)
            elif head == "MUL":
                stack.append(a * b)
            elif head == "SUB":
                if a % 2 != 0 and b % 2 != 0:
                    stack.append(b - a)
                else:
                    stack.append(a - b)
            else:
                if b == 0:
                    stack.append(a)
                    stack.append(0)
                else:
                    stack.append(_trunc_div(a, b))
            pc += 1

        elif head == "STORE":
            if argc != 1 or not _IDENT.match(parts[1]):
                raise ValueError("STORE 参数错误")
            if not stack:
                raise ValueError("STORE 执行时栈内元素不足")
            set_reg(parts[1], pop())
            pc += 1

        elif head == "LOAD":
            if argc != 1 or not _IDENT.match(parts[1]):
                raise ValueError("LOAD 参数错误")
            stack.append(read_reg(parts[1]))
            pc += 1

        elif head == "SAVE":
            if argc != 0:
                raise ValueError("SAVE 不接受参数")
            frames.append([len(stack), []])
            pc += 1

        elif head == "ROLLBACK":
            if argc != 0:
                raise ValueError("ROLLBACK 不接受参数")
            if not frames:
                raise ValueError("没有未关闭的事务可回滚")
            base, undo = frames.pop()
            for entry in reversed(undo):
                if entry[0] == 0:
                    stack.insert(entry[1], entry[2])
                else:
                    if entry[2] is None:
                        regs.pop(entry[1], None)
                    else:
                        regs[entry[1]] = entry[2]
            del stack[base:]
            pc += 1

        elif head == "COMMIT":
            if argc != 0:
                raise ValueError("COMMIT 不接受参数")
            if not frames:
                raise ValueError("没有未关闭的事务可提交")
            _base, undo = frames.pop()
            if frames:
                frames[-1][1].extend(undo)
            if stack:
                top = pop()
                if top % 2 != 0:
                    audit += top
                else:
                    audit -= top
            pc += 1

        elif head == "LOOP":
            if argc != 1:
                raise ValueError("LOOP 参数错误")
            arg = parts[1]
            if _INT.match(arg):
                count = int(arg)
            elif _IDENT.match(arg):
                count = read_reg(arg)
            else:
                raise ValueError("LOOP 参数错误")
            if count <= 0:
                pc = match_end[pc] + 1
            else:
                loop_frames.append([pc, count])
                pc += 1

        elif head == "END":
            if argc != 0:
                raise ValueError("END 不接受参数")
            if not loop_frames:
                raise ValueError("多余的 END 指令")
            lp, rem = loop_frames[-1]
            rem -= 1
            if rem > 0:
                loop_frames[-1][1] = rem
                pc = lp + 1
            else:
                loop_frames.pop()
                pc += 1

        else:
            raise ValueError("未知指令：" + head)

    if frames:
        raise ValueError("程序结束时仍有未关闭的 SAVE 事务")

    return stack, regs, audit
