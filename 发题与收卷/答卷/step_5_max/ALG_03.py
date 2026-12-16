from collections import deque
from heapq import heappop, heappush


def eval_stack_dsl(program: list[str]) -> tuple[list[int], dict[str, int], int]:
    import re

    ident = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
    integer = re.compile(r"^[+-]?\d+$")

    # Parse the static LOOP/END structure first.  Instruction semantics are
    # checked only when executed, so a skipped loop body may contain bad ops.
    instructions = []
    loop_stack = []
    for raw in program:
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        idx = len(instructions)
        node = [parts[0], parts[1:], None]
        instructions.append(node)
        if parts[0] == "LOOP":
            if len(parts) != 2:
                # Keep parsing structure; execution will report the error.
                pass
            loop_stack.append(idx)
        elif parts[0] == "END":
            if parts[1:] or not loop_stack:
                raise ValueError("unpaired END")
            opening = loop_stack.pop()
            instructions[opening][2] = idx
            node[2] = opening
    if loop_stack:
        raise ValueError("unclosed LOOP")

    stack = []
    regs = {}
    audit = 0
    transactions = []

    def undo_stack_pop(value):
        transactions[-1].append(("pop", value))

    def undo_stack_push():
        transactions[-1].append(("push", None))

    def push(value):
        if transactions:
            undo_stack_push()
        stack.append(value)

    def pop():
        value = stack.pop()
        if transactions:
            undo_stack_pop(value)
        return value

    def set_reg(name, value):
        if transactions:
            transactions[-1].append(("reg", name, name in regs, regs.get(name)))
        regs[name] = value

    def read_reg(name):
        if name not in regs:
            return -1
        value = regs[name]
        set_reg(name, value - 1)
        return value

    def need_args(args, count):
        if len(args) != count:
            raise ValueError("wrong argument count")

    def check_name(name):
        if not ident.fullmatch(name):
            raise ValueError("invalid register name")

    def rollback():
        log = transactions.pop()
        for record in reversed(log):
            kind = record[0]
            if kind == "push":
                stack.pop()
            elif kind == "pop":
                stack.append(record[1])
            else:
                _, name, existed, old = record
                if existed:
                    regs[name] = old
                else:
                    regs.pop(name, None)

    pc = 0
    loops = []  # [body_pc, remaining]
    while pc < len(instructions):
        op, args, jump = instructions[pc]
        if op == "LOOP":
            need_args(args, 1)
            token = args[0]
            if integer.fullmatch(token):
                count = int(token)
            else:
                check_name(token)
                count = read_reg(token)
            if count <= 0:
                pc = jump + 1
            else:
                loops.append([pc + 1, count])
                pc += 1
            continue
        if op == "END":
            if not loops:
                raise ValueError("unpaired END")
            loops[-1][1] -= 1
            if loops[-1][1] > 0:
                pc = loops[-1][0]
            else:
                loops.pop()
                pc += 1
            continue
        if op == "PUSH":
            need_args(args, 1)
            if not integer.fullmatch(args[0]):
                raise ValueError("invalid integer")
            push(int(args[0]))
        elif op in ("ADD", "MUL", "SUB", "DIV"):
            if len(stack) < 2:
                raise ValueError("stack underflow")
            b, a = pop(), pop()
            if op == "ADD":
                value = a + b
            elif op == "MUL":
                value = a * b
            elif op == "SUB":
                value = b - a if a % 2 != 0 and b % 2 != 0 else a - b
            elif b == 0:
                push(a)
                push(0)
                pc += 1
                continue
            else:
                quotient = abs(a) // abs(b)
                value = -quotient if (a < 0) != (b < 0) else quotient
            push(value)
        elif op == "STORE":
            need_args(args, 1)
            check_name(args[0])
            if not stack:
                raise ValueError("stack underflow")
            set_reg(args[0], pop())
        elif op == "LOAD":
            need_args(args, 1)
            check_name(args[0])
            push(read_reg(args[0]))
        elif op == "SAVE":
            need_args(args, 0)
            transactions.append([])
        elif op == "ROLLBACK":
            need_args(args, 0)
            if not transactions:
                raise ValueError("no transaction")
            rollback()
        elif op == "COMMIT":
            need_args(args, 0)
            if not transactions:
                raise ValueError("no transaction")
            transactions.pop()
            if stack:
                top = pop()
                audit += top if top % 2 != 0 else -top
        else:
            raise ValueError("unknown instruction")
        pc += 1
    if transactions:
        raise ValueError("unclosed SAVE")
    return stack, regs, audit
