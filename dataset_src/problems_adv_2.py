# -*- coding: utf-8 -*-
"""第 4 批后半：深水区对抗性专题 ADV_06 ~ ADV_10（二进制 1 + 安全 1 + 内存 2）。"""

PROBLEMS_ADV_2 = [
    {
        "id": "ADV_06",
        "category": "Adversarial",
        "difficulty": "Extreme",
        "title": "bfloat16批量舍入转码",
        "entry_point": "encode_bfloat16_stream",
        "prompt": r'''请仅使用 Python 3.10+ 标准库实现 IEEE-754 binary32 到大端 bfloat16 的批量转码函数：
`def encode_bfloat16_stream(raw: bytes, mode: str = "rne") -> bytes:`

【输入与输出】
1. `raw` 为若干 4 字节大端无符号位模式（IEEE-754 binary32）首尾拼接的字节串；若 `len(raw) % 4 != 0` 抛 `ValueError`；`raw` 为空返回 `b""`。
2. 输出为等量 2 字节大端 bfloat16 位模式首尾拼接的字节串：每个结果等于对应 32 位输入舍弃低 16 位并按 `mode` 舍入后的高 16 位（bfloat16 即 binary32 的高 16 位：1 位符号、8 位指数、7 位尾数）。
3. `mode` 仅支持：
   - `"rne"`：向最近偶数舍入（ties-to-even）；
   - `"rtz"`：向零截断（直接取高 16 位）；
   - 其他值抛 `ValueError`。
4. 特殊值规则（两种 mode 均适用）：
   - 任意 NaN（指数全 1 且低 23 位尾数非 0，不论符号与负载）统一规范化为 `0x7FC0`；
   - `+inf` / `-inf`（`0x7F800000` / `0xFF800000`）原样保留为 `0x7F80` / `0xFF80`；
   - `+0.0` / `-0.0` 原样保留为 `0x0000` / `0x8000`；
   - 其他有限数（含次正规数）：
     - `"rtz"` 直接取高 16 位（`u >> 16`）；
     - `"rne"` 令 `hi = u >> 16`、`lo = u & 0xFFFF`：若 `lo > 0x8000`，或 `lo == 0x8000` 且 `hi` 为奇数，则 `hi += 1`；若舍入后的高 16 位绝对值超过 `0x7F7F`，则按符号溢出为 `0x7F80`（正无穷）或 `0xFF80`（负无穷）。该规则对次正规数与带符号零同样成立。
''',
        "buggy_code": "",
        "reference_solution": r'''import struct


def encode_bfloat16_stream(raw: bytes, mode: str = "rne") -> bytes:
    if mode not in ("rne", "rtz"):
        raise ValueError("unsupported rounding mode")
    if len(raw) % 4 != 0:
        raise ValueError("raw length must be a multiple of 4")
    if not raw:
        return b""

    count = len(raw) // 4
    words = struct.unpack(">%dI" % count, raw)
    out = bytearray(2 * count)
    j = 0
    for u in words:
        exponent = (u >> 23) & 0xFF
        mantissa = u & 0x7FFFFF
        if exponent == 0xFF:
            if mantissa != 0:
                h = 0x7FC0
            else:
                h = 0x7F80 | ((u >> 16) & 0x8000)
        else:
            hi = u >> 16
            if mode == "rne":
                lo = u & 0xFFFF
                if lo > 0x8000 or (lo == 0x8000 and (hi & 1)):
                    hi += 1
                if (hi & 0x7FFF) > 0x7F7F:
                    hi = 0xFF80 if (hi & 0x8000) else 0x7F80
            h = hi
        out[j] = (h >> 8) & 0xFF
        out[j + 1] = h & 0xFF
        j += 2
    return bytes(out)
''',
        "test_code": r'''import random
import struct


def _pack(*words):
    return b"".join(struct.pack(">I", u & 0xFFFFFFFF) for u in words)


def _unpack16(raw):
    return [struct.unpack_from(">H", raw, i)[0] for i in range(0, len(raw), 2)]


def _slow_convert(u, mode):
    exponent = (u >> 23) & 0xFF
    mantissa = u & 0x7FFFFF
    if exponent == 0xFF:
        if mantissa != 0:
            return 0x7FC0
        return 0x7F80 | ((u >> 16) & 0x8000)
    hi = u >> 16
    if mode == "rne":
        lo = u & 0xFFFF
        if lo > 0x8000 or (lo == 0x8000 and (hi & 1)):
            hi += 1
        if (hi & 0x7FFF) > 0x7F7F:
            return 0xFF80 if (hi & 0x8000) else 0x7F80
    return hi


def run_basic_tests(func):
    assert func(_pack(0x3F800000, 0xC0200000, 0x40000000)) == bytes.fromhex("3f80c0204000")
    assert _unpack16(func(_pack(0x3F80C000, 0x3F81FFFF), "rne")) == [0x3F81, 0x3F82]
    assert _unpack16(func(_pack(0x3F80C000, 0x3F81FFFF), "rtz")) == [0x3F80, 0x3F81]
    assert _unpack16(func(_pack(0x40490FDB))) == [0x4049]


def run_edge_tests(func):
    assert func(b"") == b""
    assert func(b"", "rtz") == b""
    for bad_len in (b"\x00", b"\x00\x00\x00", b"\x00" * 5):
        try:
            func(bad_len)
        except ValueError:
            pass
        else:
            raise AssertionError("长度非 4 的倍数必须抛出 ValueError")
    for bad_mode in ("floor", "RNE", ""):
        try:
            func(_pack(0x3F800000), bad_mode)
        except ValueError:
            pass
        else:
            raise AssertionError("非法 mode 必须抛出 ValueError")

    cases = [
        (0x7FC00000, 0x7FC0),
        (0x7F800001, 0x7FC0),
        (0xFFC00001, 0x7FC0),
        (0xFFFFFFFF, 0x7FC0),
        (0x7F800000, 0x7F80),
        (0xFF800000, 0xFF80),
        (0x00000000, 0x0000),
        (0x80000000, 0x8000),
        (0x3F808000, 0x3F80),
        (0x3F818000, 0x3F82),
        (0x3F808001, 0x3F81),
        (0x3F817FFF, 0x3F81),
        (0xBF808000, 0xBF80),
        (0xBF818000, 0xBF82),
        (0x00008000, 0x0000),
        (0x00018000, 0x0002),
        (0x80008001, 0x8001),
        (0x80008000, 0x8000),
        (0x7F7FFFFF, 0x7F80),
        (0xFF7FFFFF, 0xFF80),
        (0x7F7F7FFF, 0x7F7F),
    ]
    for u, expected_rne in cases:
        assert _unpack16(func(_pack(u), "rne")) == [expected_rne], hex(u)
    rtz_cases = [
        (0x7FC00000, 0x7FC0),
        (0x7F800001, 0x7FC0),
        (0x7F800000, 0x7F80),
        (0xFF800000, 0xFF80),
        (0x00018000, 0x0001),
        (0x7F7FFFFF, 0x7F7F),
        (0xFF7FFFFF, 0xFF7F),
        (0x3F818000, 0x3F81),
    ]
    for u, expected_rtz in rtz_cases:
        assert _unpack16(func(_pack(u), "rtz")) == [expected_rtz], hex(u)


def run_perf_test(func):
    import time
    import tracemalloc

    rng = random.Random(99)
    words = []
    specials = [0x7FC00000, 0x7F800000, 0xFF800000, 0x00000000, 0x80000000, 0x7F7FFFFF]
    for _ in range(30000):
        if rng.random() < 0.05:
            words.append(rng.choice(specials))
        else:
            words.append(rng.getrandbits(32))
    raw = struct.pack(">%dI" % len(words), *words)
    expected_rne = b"".join(struct.pack(">H", _slow_convert(u, "rne")) for u in words)

    t0 = time.perf_counter()
    out = func(raw, "rne")
    out_rtz = func(raw, "rtz")
    dt = time.perf_counter() - t0
    assert out == expected_rne
    assert len(out_rtz) == 60000
    assert dt < 0.8, f"too slow: {dt:.3f}s"

    tracemalloc.start()
    try:
        out2 = func(raw[:8000 * 4], "rne")
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert out2 == expected_rne[:8000 * 2]
    assert peak < 24 * 1024 * 1024, f"peak memory too high: {peak}"
''',
    },
    {
        "id": "ADV_07",
        "category": "Adversarial",
        "difficulty": "Hard",
        "title": "归档清单路径穿越校验",
        "entry_point": "validate_archive_manifest",
        "prompt": r'''请仅使用 Python 3.10+ 标准库实现模拟安全解压的归档清单路径校验与虚拟文件系统函数：
`def validate_archive_manifest(entries: list[dict]) -> dict:`

【输入】`entries` 每项为 `{"path": str, "kind": "file"|"dir"|"symlink"|"hardlink", "target": str（仅 symlink/hardlink 需要）}`。若 `kind` 不在上述 4 种之一，立即抛 `ValueError`。

【路径规范化与校验顺序】对每个条目按以下顺序判定，首个命中的原因记入拒绝列表：
1. 路径语法检查：
   - `path` 非字符串、为空串、含 NUL 字符 `\x00`、含反斜杠 `\`、以 `/` 开头、或形如 Windows 盘符（`^[A-Za-z]:`）→ `"INVALID_PATH"`；
   - 按 `/` 切分后，若任一分量等于 `..`（即使最终能回到根内，如 `a/../b`）→ `"PATH_TRAVERSAL"`；
   - 空分量与 `.` 分量忽略；规范化后若无任何剩余分量（如 `""`、`"."`、`"./."`、`"//"`）→ `"INVALID_PATH"`。
2. 父目录解析：沿父路径逐级解析已有符号链接（最多 40 次跳转）：
   - 中间分量若命中已存在的普通文件（含硬链接节点）→ `"NOT_A_DIRECTORY"`；
   - 符号链接跳转超过 40 次 → `"SYMLINK_LOOP"`；
   - 父路径中不存在的目录分量会被隐式创建为目录（tar 解压语义），不要求显式目录条目先出现；但若该条目在后续校验中被拒绝，则本次为它隐式创建的目录不得保留（无副作用回滚）。
3. 规范化后的完整路径若已存在节点（含隐式目录）：
   - 唯一例外：新条目 `kind == "dir"` 且已存在节点仅为隐式目录时，允许将其转为显式目录并接受；
   - 其余情况（含隐式目录路径被普通文件占用、重复目录、重复文件等）→ `"DUPLICATE"`。
4. 按条目类型校验并提交：
   - `symlink`：`target` 必须为非空字符串，不得含 NUL/反斜杠、不得以 `/` 开头、不得为盘符形式；以该符号链接所在目录的规范化真实路径为基准，对 `target` 做词法归一化（`.` 忽略，`..` 向上一级），若向上越过归档根目录则拒绝 `"SYMLINK_ESCAPE"`；否则记录其规范化目标路径（允许指向尚不存在的路径或根目录）；
   - `hardlink`：`target` 先按与 `path` 相同的规则做语法与 `..` 检查，再沿符号链接解析到已接受的普通文件节点（不是目录、不是悬空）；若 `target` 非法、缺失、指向目录或解析失败/成环，一律拒绝 `"DANGLING_HARDLINK"`；成功后在新路径创建普通文件节点；
   - `dir` / `file`：分别创建或显式化目录节点、创建普通文件节点。
5. 返回 `{"accepted": list[str], "rejected": list[dict]}`：
   - `accepted` 按条目处理顺序记录被接受条目的规范化相对路径（如 `"docs/readme.md"`，经符号链接解析父目录后使用真实路径）；
   - `rejected` 每项为 `{"index": int, "reason": str}`（`index` 为原输入下标，按输入顺序）。
''',
        "buggy_code": "",
        "reference_solution": r'''_ALLOWED_KINDS = {"file", "dir", "symlink", "hardlink"}


def _is_drive(path: str) -> bool:
    if len(path) < 2 or path[1] != ":":
        return False
    ch = path[0]
    return ("a" <= ch <= "z") or ("A" <= ch <= "Z")


def _split_path(path):
    if not isinstance(path, str) or path == "":
        return None, "INVALID_PATH"
    if "\x00" in path or "\\" in path or path.startswith("/") or _is_drive(path):
        return None, "INVALID_PATH"
    comps = []
    for part in path.split("/"):
        if part == "" or part == ".":
            continue
        if part == "..":
            return None, "PATH_TRAVERSAL"
        comps.append(part)
    if not comps:
        return None, "INVALID_PATH"
    return comps, None


def _canonical_symlink_target(parent_comps, target):
    if not isinstance(target, str) or target == "":
        return None
    if "\x00" in target or "\\" in target or target.startswith("/") or _is_drive(target):
        return None
    stack = list(parent_comps)
    for part in target.split("/"):
        if part == "" or part == ".":
            continue
        if part == "..":
            if not stack:
                return None
            stack.pop()
        else:
            stack.append(part)
    return tuple(stack)


def _resolve_dir(comps, nodes, created=None):
    resolved = []
    pending = list(comps)
    hops = 0
    while pending:
        comp = pending.pop(0)
        path = "/".join(resolved + [comp])
        node = nodes.get(path)
        if node is None:
            nodes[path] = {"kind": "dir", "explicit": False}
            if created is not None:
                created.append(path)
            resolved.append(comp)
            continue
        kind = node["kind"]
        if kind == "dir":
            resolved.append(comp)
            continue
        if kind == "symlink":
            hops += 1
            if hops > 40:
                return None, "SYMLINK_LOOP"
            pending = list(node["target"]) + pending
            resolved = []
            continue
        return None, "NOT_A_DIRECTORY"
    return tuple(resolved), None


def _rollback(nodes, created):
    for path in reversed(created):
        node = nodes.get(path)
        if node is not None and node["kind"] == "dir" and not node.get("explicit", False):
            nodes.pop(path, None)


def _resolve_existing_file(comps, nodes):
    resolved = []
    pending = list(comps)
    hops = 0
    while pending:
        comp = pending.pop(0)
        path = "/".join(resolved + [comp])
        node = nodes.get(path)
        if node is None:
            return None
        kind = node["kind"]
        if kind == "symlink":
            hops += 1
            if hops > 40:
                return None
            pending = list(node["target"]) + pending
            resolved = []
            continue
        if pending:
            if kind != "dir":
                return None
            resolved.append(comp)
        else:
            if kind != "file":
                return None
            return tuple(resolved + [comp])
    return None


def validate_archive_manifest(entries: list[dict]) -> dict:
    nodes: dict[str, dict] = {}
    accepted: list[str] = []
    rejected: list[dict] = []

    for index, entry in enumerate(entries):
        kind = entry.get("kind")
        if kind not in _ALLOWED_KINDS:
            raise ValueError(f"invalid kind: {kind!r}")
        comps, reason = _split_path(entry.get("path"))
        if reason is not None:
            rejected.append({"index": index, "reason": reason})
            continue
        created: list[str] = []
        parent, reason = _resolve_dir(comps[:-1], nodes, created)
        if reason is not None:
            _rollback(nodes, created)
            rejected.append({"index": index, "reason": reason})
            continue
        full_path = "/".join(parent + (comps[-1],))
        existing = nodes.get(full_path)
        if existing is not None:
            is_implicit_dir_promotion = (
                kind == "dir"
                and existing["kind"] == "dir"
                and not existing.get("explicit", False)
            )
            if not is_implicit_dir_promotion:
                _rollback(nodes, created)
                rejected.append({"index": index, "reason": "DUPLICATE"})
                continue

        if kind == "symlink":
            canonical = _canonical_symlink_target(parent, entry.get("target"))
            if canonical is None:
                _rollback(nodes, created)
                rejected.append({"index": index, "reason": "SYMLINK_ESCAPE"})
                continue
            nodes[full_path] = {"kind": "symlink", "target": canonical, "explicit": True}
            accepted.append(full_path)
        elif kind == "hardlink":
            target_comps, target_err = _split_path(entry.get("target"))
            if target_err is not None or _resolve_existing_file(target_comps, nodes) is None:
                _rollback(nodes, created)
                rejected.append({"index": index, "reason": "DANGLING_HARDLINK"})
                continue
            nodes[full_path] = {"kind": "file", "explicit": True}
            accepted.append(full_path)
        elif kind == "dir":
            if existing is not None:
                existing["explicit"] = True
            else:
                nodes[full_path] = {"kind": "dir", "explicit": True}
            accepted.append(full_path)
        else:
            nodes[full_path] = {"kind": "file", "explicit": True}
            accepted.append(full_path)

    return {"accepted": accepted, "rejected": rejected}
''',
        "test_code": r'''def run_basic_tests(func):
    entries = [
        {"path": "docs/readme.md", "kind": "file"},
        {"path": "docs/", "kind": "dir"},
        {"path": "./src//main.py", "kind": "file"},
        {"path": "link", "kind": "symlink", "target": "docs"},
        {"path": "link/new.txt", "kind": "file"},
        {"path": "dup", "kind": "file"},
        {"path": "dup", "kind": "file"},
    ]
    out = func(entries)
    assert out["accepted"] == ["docs/readme.md", "docs", "src/main.py", "link", "docs/new.txt", "dup"]
    assert out["rejected"] == [{"index": 6, "reason": "DUPLICATE"}]

    out2 = func([
        {"path": "a/b/c.txt", "kind": "file"},
        {"path": "a/b", "kind": "dir"},
        {"path": "a/b/", "kind": "dir"},
        {"path": "h1", "kind": "hardlink", "target": "a/b/c.txt"},
    ])
    assert out2["accepted"] == ["a/b/c.txt", "a/b", "h1"]
    assert out2["rejected"] == [{"index": 2, "reason": "DUPLICATE"}]


def run_edge_tests(func):
    # 路径语法与穿越
    bad_paths = [
        ("", "file", "INVALID_PATH"),
        (".", "file", "INVALID_PATH"),
        ("./.", "file", "INVALID_PATH"),
        ("//", "file", "INVALID_PATH"),
        ("/etc/passwd", "file", "INVALID_PATH"),
        ("a\\b.txt", "file", "INVALID_PATH"),
        ("C:/Windows/system.ini", "file", "INVALID_PATH"),
        ("c:relative", "file", "INVALID_PATH"),
        ("../secret", "file", "PATH_TRAVERSAL"),
        ("a/../b", "file", "PATH_TRAVERSAL"),
        ("a/b/../../c", "file", "PATH_TRAVERSAL"),
    ]
    entries = [{"path": p, "kind": k} for p, k, _ in bad_paths]
    out = func(entries)
    assert out["accepted"] == []
    assert out["rejected"] == [{"index": i, "reason": r} for i, (_, _, r) in enumerate(bad_paths)]

    # 符号链接逃逸、合法内指与链式解析
    entries2 = [
        {"path": "a/esc1", "kind": "symlink", "target": "../../outside"},
        {"path": "esc2", "kind": "symlink", "target": "/etc"},
        {"path": "esc3", "kind": "symlink", "target": ".."},
        {"path": "esc4", "kind": "symlink", "target": "a\\b"},
        {"path": "esc5", "kind": "symlink", "target": ""},
        {"path": "inner", "kind": "symlink", "target": "a/../target"},
        {"path": "target/ok.txt", "kind": "file"},
    ]
    out2 = func(entries2)
    assert [r["index"] for r in out2["rejected"]] == list(range(5))
    assert all(r["reason"] in ("SYMLINK_ESCAPE", "INVALID_PATH") for r in out2["rejected"])
    assert out2["accepted"] == ["inner", "target/ok.txt"]

    # 符号链接环
    entries3 = [
        {"path": "x", "kind": "symlink", "target": "y"},
        {"path": "y", "kind": "symlink", "target": "x"},
        {"path": "x/file.txt", "kind": "file"},
    ]
    out3 = func(entries3)
    assert out3["accepted"] == ["x", "y"]
    assert out3["rejected"] == [{"index": 2, "reason": "SYMLINK_LOOP"}]

    # 经由符号链接目录写入后与真实路径视为同一节点
    entries4 = [
        {"path": "d", "kind": "dir"},
        {"path": "alias", "kind": "symlink", "target": "d"},
        {"path": "alias/a.txt", "kind": "file"},
        {"path": "d/a.txt", "kind": "file"},
    ]
    out4 = func(entries4)
    assert out4["accepted"] == ["d", "alias", "d/a.txt"]
    assert out4["rejected"] == [{"index": 3, "reason": "DUPLICATE"}]

    # 父路径为普通文件
    entries5 = [
        {"path": "p", "kind": "file"},
        {"path": "p/child.txt", "kind": "file"},
        {"path": "k/a", "kind": "file"},
        {"path": "k", "kind": "file"},
    ]
    out5 = func(entries5)
    assert out5["rejected"] == [
        {"index": 1, "reason": "NOT_A_DIRECTORY"},
        {"index": 3, "reason": "DUPLICATE"},
    ]

    # 硬链接校验
    entries6 = [
        {"path": "f1", "kind": "file"},
        {"path": "dir1", "kind": "dir"},
        {"path": "s1", "kind": "symlink", "target": "f1"},
        {"path": "h_ok", "kind": "hardlink", "target": "f1"},
        {"path": "h_via_sym", "kind": "hardlink", "target": "s1"},
        {"path": "h_missing", "kind": "hardlink", "target": "nope"},
        {"path": "h_dir", "kind": "hardlink", "target": "dir1"},
        {"path": "h_trav", "kind": "hardlink", "target": "../f1"},
        {"path": "loop", "kind": "symlink", "target": "loop"},
        {"path": "h_loop", "kind": "hardlink", "target": "loop"},
    ]
    out6 = func(entries6)
    assert out6["accepted"] == ["f1", "dir1", "s1", "h_ok", "h_via_sym", "loop"]
    assert out6["rejected"] == [
        {"index": 5, "reason": "DANGLING_HARDLINK"},
        {"index": 6, "reason": "DANGLING_HARDLINK"},
        {"index": 7, "reason": "DANGLING_HARDLINK"},
        {"index": 9, "reason": "DANGLING_HARDLINK"},
    ]

    # 重复检查优先于符号链接目标校验
    entries7 = [
        {"path": "z", "kind": "file"},
        {"path": "z", "kind": "symlink", "target": "/escape"},
        {"path": "f2", "kind": "file"},
        {"path": "f2", "kind": "hardlink", "target": "missing"},
    ]
    out7 = func(entries7)
    assert out7["rejected"] == [
        {"index": 1, "reason": "DUPLICATE"},
        {"index": 3, "reason": "DUPLICATE"},
    ]

    # 被拒绝的条目不得留下隐式父目录副作用
    entries8 = [
        {"path": "ghost/esc", "kind": "symlink", "target": "../../outside"},
        {"path": "ghost", "kind": "file"},
        {"path": "tmp2/sub", "kind": "file"},
        {"path": "tmp2/sub", "kind": "file"},
        {"path": "tmp2", "kind": "file"},
    ]
    out8 = func(entries8)
    assert out8["accepted"] == ["ghost", "tmp2/sub"]
    assert out8["rejected"] == [
        {"index": 0, "reason": "SYMLINK_ESCAPE"},
        {"index": 3, "reason": "DUPLICATE"},
        {"index": 4, "reason": "DUPLICATE"},
    ]

    # 非法 kind
    try:
        func([{"path": "a", "kind": "fifo"}])
    except ValueError:
        pass
    else:
        raise AssertionError("非法 kind 必须抛出 ValueError")

    assert func([]) == {"accepted": [], "rejected": []}


def run_perf_test(func):
    import time
    import tracemalloc

    entries = []
    for i in range(40):
        entries.append({"path": f"d{i}", "kind": "dir"})
    for i in range(40):
        for j in range(50):
            entries.append({"path": f"d{i}/f{j}.bin", "kind": "file"})
    for i in range(500):
        entries.append({"path": f"s{i}", "kind": "symlink", "target": f"d{i % 40}"})
    for i in range(500):
        entries.append({"path": f"s{i}/x{i}.txt", "kind": "file"})
    for i in range(500):
        entries.append({"path": f"h{i}", "kind": "hardlink", "target": f"d{i % 40}/f0.bin"})
    for i in range(100):
        entries.append({"path": f"d0/f{i % 50}.bin", "kind": "file"})

    t0 = time.perf_counter()
    out = func(entries)
    dt = time.perf_counter() - t0
    assert len(out["accepted"]) == 3540
    assert len(out["rejected"]) == 100
    assert all(r["reason"] == "DUPLICATE" for r in out["rejected"])
    assert dt < 1.0, f"too slow: {dt:.3f}s"

    tracemalloc.start()
    try:
        out2 = func(entries[:600])
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert len(out2["accepted"]) + len(out2["rejected"]) == 600
    assert peak < 32 * 1024 * 1024, f"peak memory too high: {peak}"
''',
    },
    {
        "id": "ADV_08",
        "category": "Adversarial",
        "difficulty": "Extreme",
        "title": "抗回溯灾难扩展通配匹配器",
        "entry_point": "safe_glob_match",
        "prompt": r'''请仅使用 Python 3.10+ 标准库实现支持扩展通配语法、且能抵抗灾难性正则回溯（ReDoS）的整串匹配函数：
`def safe_glob_match(pattern: str, text: str) -> bool:`

【匹配语义：必须匹配整个 `text`】
1. 普通字符匹配自身，大小写敏感；`*` 匹配任意长度（含 0）的任意字符序列（可跨换行）；`?` 匹配恰好 1 个任意字符。
2. 转义：`\` 使其后的单个字符按字面量匹配；末尾孤立 `\` 抛 `ValueError`。
3. 字符类 `[...]`：
   - 首字符 `!` 表示取反（仅 `!` 表示取反，`^` 按普通字符处理）；
   - 支持单字符与范围 `a-z`（按 Unicode 码点比较）；`-` 出现在类首或类尾时按字面量 `-` 处理；`\` 在类内同样转义下一字符；
   - `]` 结束字符类；若需匹配字面量 `]` 必须写作 `\]`；类内不允许用未转义的 `]` 作为首字符字面量；
   - 空类（如 `[]`、`[!]`）或反向范围（如 `[z-a]`）或未闭合 `[` 抛 `ValueError`。
4. 花括号选择 `{alt1,alt2,...}`：
   - 按顶层未转义逗号分割备选分支，支持任意嵌套花括号（内部逗号归属内层花括号）；每个分支可为空序列（如 `{a,}` 匹配 `"a"` 或空串）；
   - 空花括号 `{}`、未闭合 `{` 或括号外多余的 `}` 抛 `ValueError`；
   - 转义 `\{`、`\}`、`\,` 均按字面量匹配；花括号外未转义的逗号按字面量匹配；字符类内部的 `{`、`}`、`,` 均按字面量处理。
5. 对于畸形模式，必须在匹配开始前抛出 `ValueError`。

【性能红线】评测会使用形如 `a*a*a*a*...*b` 对数千个 `a` 的对抗输入，禁止使用指数级回溯的递归/朴素正则引擎；须在 0.5 秒内完成单次匹配（评测脚本自身容差 0.8 秒）。
''',
        "buggy_code": "",
        "reference_solution": r'''class _Parser:
    def __init__(self, pattern: str) -> None:
        self.s = pattern
        self.i = 0
        self.n = len(pattern)

    def parse(self):
        node = self._parse_seq(False)
        if self.i != self.n:
            raise ValueError("unmatched }")
        return node

    def _parse_seq(self, in_brace: bool):
        parts = []
        while self.i < self.n:
            ch = self.s[self.i]
            if in_brace and (ch == "," or ch == "}"):
                break
            if not in_brace and ch == "}":
                raise ValueError("unmatched }")
            parts.append(self._parse_atom())
        return ("seq", parts)

    def _parse_atom(self):
        ch = self.s[self.i]
        if ch == "\\":
            self.i += 1
            if self.i >= self.n:
                raise ValueError("trailing escape")
            lit = self.s[self.i]
            self.i += 1
            return ("lit", lit)
        if ch == "*":
            self.i += 1
            return ("star",)
        if ch == "?":
            self.i += 1
            return ("any",)
        if ch == "[":
            return self._parse_class()
        if ch == "{":
            self.i += 1
            return self._parse_brace()
        self.i += 1
        return ("lit", ch)

    def _parse_brace(self):
        if self.i < self.n and self.s[self.i] == "}":
            raise ValueError("empty braces")
        alts = []
        while True:
            alts.append(self._parse_seq(True))
            if self.i >= self.n:
                raise ValueError("unclosed {")
            ch = self.s[self.i]
            if ch == ",":
                self.i += 1
                continue
            if ch == "}":
                self.i += 1
                break
        if len(alts) == 1:
            return alts[0]
        return ("alt", alts)

    def _parse_class(self):
        self.i += 1
        neg = False
        if self.i < self.n and self.s[self.i] == "!":
            neg = True
            self.i += 1
        items = []
        while self.i < self.n:
            ch = self.s[self.i]
            if ch == "]":
                self.i += 1
                if not items:
                    raise ValueError("empty class")
                return ("class", neg, tuple(items))
            if ch == "\\":
                self.i += 1
                if self.i >= self.n:
                    raise ValueError("trailing escape")
                c = self.s[self.i]
                self.i += 1
            else:
                c = ch
                self.i += 1
            if (
                self.i < self.n
                and self.s[self.i] == "-"
                and self.i + 1 < self.n
                and self.s[self.i + 1] != "]"
            ):
                self.i += 1
                if self.s[self.i] == "\\":
                    self.i += 1
                    if self.i >= self.n:
                        raise ValueError("trailing escape")
                    d = self.s[self.i]
                    self.i += 1
                else:
                    d = self.s[self.i]
                    self.i += 1
                if c > d:
                    raise ValueError("invalid range")
                items.append((c, d))
            else:
                items.append((c, c))
        raise ValueError("unclosed class")


def _compile(node):
    eps = []
    trans = []

    def new_state():
        eps.append([])
        trans.append([])
        return len(eps) - 1

    def build(nd):
        kind = nd[0]
        if kind == "seq":
            parts = nd[1]
            if not parts:
                s = new_state()
                e = new_state()
                eps[s].append(e)
                return s, e
            s, e = build(parts[0])
            for p in parts[1:]:
                s2, e2 = build(p)
                eps[e].append(s2)
                e = e2
            return s, e
        if kind == "alt":
            s = new_state()
            e = new_state()
            for p in nd[1]:
                s2, e2 = build(p)
                eps[s].append(s2)
                eps[e2].append(e)
            return s, e
        if kind == "lit":
            s = new_state()
            e = new_state()
            trans[s].append((1, nd[1], None, e))
            return s, e
        if kind == "any":
            s = new_state()
            e = new_state()
            trans[s].append((0, None, None, e))
            return s, e
        if kind == "class":
            s = new_state()
            e = new_state()
            trans[s].append((2, nd[1], nd[2], e))
            return s, e
        if kind == "star":
            s = new_state()
            e = new_state()
            eps[s].append(e)
            trans[s].append((0, None, None, s))
            return s, e
        raise ValueError("bad node")

    start, accept = build(node)
    return start, accept, eps, trans


def safe_glob_match(pattern: str, text: str) -> bool:
    if not isinstance(pattern, str) or not isinstance(text, str):
        raise TypeError("pattern and text must be str")
    node = _Parser(pattern).parse()
    start, accept, eps, trans = _compile(node)
    n_states = len(eps)
    closure = [0] * n_states
    for st in range(n_states):
        seen = 0
        stack = [st]
        while stack:
            x = stack.pop()
            bit = 1 << x
            if seen & bit:
                continue
            seen |= bit
            stack.extend(eps[x])
        closure[st] = seen
    accept_bit = 1 << accept
    cur = closure[start]
    for ch in text:
        nxt = 0
        mask = cur
        while mask:
            low = mask & -mask
            st = low.bit_length() - 1
            mask ^= low
            for kind, a1, a2, tgt in trans[st]:
                if kind == 0:
                    nxt |= closure[tgt]
                elif kind == 1:
                    if ch == a1:
                        nxt |= closure[tgt]
                else:
                    hit = False
                    for lo, hi in a2:
                        if lo <= ch <= hi:
                            hit = True
                            break
                    if hit != a1:
                        nxt |= closure[tgt]
        cur = nxt
        if not cur:
            return False
    return bool(cur & accept_bit)
''',
        "test_code": r'''def run_basic_tests(func):
    assert func("a*b?c", "axxbyc") is True
    assert func("a*b?c", "axxb") is False
    assert func("{foo,bar}.{py,txt}", "bar.txt") is True
    assert func("{foo,bar}.{py,txt}", "baz.txt") is False
    assert func("[a-c]x", "bx") is True
    assert func("[a-c]x", "dx") is False
    assert func("a{b,{c,d}*}e", "addde") is True
    assert func("a{b,{c,d}*}e", "aeee") is False


def run_edge_tests(func):
    assert func("", "") is True
    assert func("", "a") is False
    assert func("*", "") is True
    assert func("[!0-9]ok", "aok") is True
    assert func("[!0-9]ok", "7ok") is False
    assert func(r"\*a\[b\]", "*a[b]") is True
    assert func("[-a]+", "-+") is True
    assert func("[a-]+", "-+") is True
    assert func("[\\]]", "]") is True
    assert func("[^a]", "^") is True
    assert func("{a,}", "a") is True
    assert func("{a,}", "") is True
    assert func(r"a\,b", "a,b") is True
    assert func("{a,b,}", "") is True
    assert func("{x,{y,z}}!", "z!") is True
    assert func("a{,{b,c}}d", "ad") is True
    assert func("[a-c-e]", "-") is True
    assert func("[a-c-e]", "d") is False
    assert func("line\n*", "line\nabc") is True
    assert func("?", "中") is True

    bad_patterns = ["[", "[]", "[!]", "[z-a]", "{a,b", "a}", "\\", "{}", "[a-\\", "\\x["]
    for bad in bad_patterns:
        try:
            func(bad, "anything")
        except ValueError:
            pass
        else:
            raise AssertionError(f"畸形模式应抛出 ValueError: {bad!r}")


def run_perf_test(func):
    import time
    import tracemalloc

    pat = "a*a*a*a*a*a*a*a*a*a*a*a*a*b"
    text_no = "a" * 2500
    text_yes = "a" * 2499 + "b"
    t0 = time.perf_counter()
    r1 = func(pat, text_no)
    r2 = func(pat, text_yes)
    r3 = func("{a,b}*c", "ab" * 1500 + "c")
    r4 = func("{a,{b,{c,d}}}*x", "c" * 2000 + "x")
    r5 = func("[a-z]*[0-9]", "abcxyz" * 300 + "7")
    dt = time.perf_counter() - t0
    assert r1 is False and r2 is True and r3 is True and r4 is True and r5 is True
    assert dt < 0.8, f"too slow: {dt:.3f}s"

    tracemalloc.start()
    try:
        r6 = func(pat, "a" * 800)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert r6 is False
    assert peak < 16 * 1024 * 1024, f"peak memory too high: {peak}"
''',
    },
    {
        "id": "ADV_09",
        "category": "Adversarial",
        "difficulty": "Extreme",
        "title": "弱引用观察者事件总线",
        "entry_point": "create_weak_event_bus",
        "prompt": r'''请仅使用 Python 3.10+ 标准库实现支持弱引用自动清理、重复订阅去重、重入安全与异常隔离的事件总线工厂函数：
`def create_weak_event_bus() -> "WeakEventBus":`

返回对象须实现以下方法：
- `subscribe(self, topic: str, callback, weak: bool = True) -> int`
- `unsubscribe(self, token: int) -> bool`
- `emit(self, topic: str, *args, **kwargs) -> dict`
- `subscriber_count(self, topic: str) -> int`
- `live_topics(self) -> list[str]`

【规约】
1. `topic` 必须是非空 `str`，否则抛 `ValueError`；`callback` 必须可调用，否则抛 `TypeError`。
2. `subscribe` 返回从 1 开始严格递增的整数令牌（每个总线独立计数，每次新订阅消耗一个编号；重复订阅命中已有订阅时返回原令牌且不递增）。
3. 弱引用规则（`weak=True`，默认）：
   - 绑定方法（bound method）必须使用 `weakref.WeakMethod` 持有，不得因临时绑定方法对象被回收而丢失订阅；同一个实例的同一个函数重复订阅同一 topic 视为重复订阅。
   - 普通函数、lambda、可调用对象等优先使用 `weakref.ref` 持有；若对象不支持弱引用（抛出 `TypeError`），则回退为强引用保存，保证仍可触发。
   - `weak=False` 时使用强引用保存。
   - 去重键：同一 topic 下，绑定方法按 `(__self__, __func__)` 逻辑身份比较（即使 `callback` 是每次新取出的绑定方法对象），其他可调用对象按对象身份 `id`（强/弱引用指向的原对象）比较；重复订阅返回已有令牌，不新增回调。
4. 惰性清理：弱引用对象被垃圾回收后，在后续任意 `subscribe`/`emit`/`subscriber_count`/`live_topics` 调用中应自动剔除失效订阅；`subscriber_count(topic)` 返回当前仍存活的订阅数（无订阅返回 0）；`live_topics()` 返回仍有存活订阅的 topic 排序列表。
5. `unsubscribe(token)`：存在则移除并返回 `True`（即使其弱引用已失效也返回 `True` 并清理），不存在返回 `False`。
6. `emit(topic, *args, **kwargs)`：
   - 开始时对当前存活订阅按令牌升序做快照；按令牌升序依次调用。
   - 若某个回调在本次 `emit` 执行过程中被 `unsubscribe`，轮到它时应跳过不调用；`emit` 期间新增的订阅不影响本次分发。
   - 回调抛出的任何 `Exception` 必须被捕获并继续调用后续回调（不得让异常外泄），`KeyboardInterrupt`/`SystemExit` 等 `BaseException` 不应被吞掉。
   - 返回 `{"delivered": 实际成功调用的回调数, "failed": [按调用顺序记录抛出异常的 token 列表]}`；无存活订阅或未知 topic 返回 `{"delivered": 0, "failed": []}`。
   - 必须支持在回调中重入调用 `emit`（包括同一 topic），且内外层分发互不干扰、顺序一致、不会死循环或丢失订阅。
''',
        "buggy_code": "",
        "reference_solution": r'''import weakref
from collections import defaultdict


class WeakEventBus:
    def __init__(self) -> None:
        self._next_token = 1
        self._entries: dict[str, list[dict]] = defaultdict(list)
        self._tokens: dict[int, dict] = {}

    def _resolve(self, entry: dict):
        if entry["kind"] == "strong":
            return entry["strong"]
        return entry["ref"]()

    def _prune(self, topic: str) -> list[dict]:
        entries = self._entries.get(topic)
        if not entries:
            return []
        alive: list[dict] = []
        for entry in entries:
            if self._resolve(entry) is None:
                self._tokens.pop(entry["token"], None)
            else:
                alive.append(entry)
        if alive:
            self._entries[topic] = alive
        else:
            self._entries.pop(topic, None)
        return alive

    def subscribe(self, topic: str, callback, weak: bool = True) -> int:
        if not isinstance(topic, str) or not topic:
            raise ValueError("topic must be a non-empty string")
        if not callable(callback):
            raise TypeError("callback must be callable")

        alive = self._prune(topic)
        is_bound = (
            hasattr(callback, "__self__")
            and hasattr(callback, "__func__")
            and callback.__self__ is not None
        )
        if is_bound:
            key = ("bound", id(callback.__self__), callback.__func__)
        else:
            key = ("obj", id(callback))
        for entry in alive:
            if entry["key"] == key:
                return entry["token"]

        kind = "strong"
        ref = None
        strong = None
        if weak:
            if is_bound:
                try:
                    ref = weakref.WeakMethod(callback)
                    kind = "weak"
                except TypeError:
                    kind = "strong"
            else:
                try:
                    ref = weakref.ref(callback)
                    kind = "weak"
                except TypeError:
                    kind = "strong"
        if kind == "strong":
            strong = callback

        token = self._next_token
        self._next_token += 1
        entry = {
            "token": token,
            "key": key,
            "kind": kind,
            "ref": ref,
            "strong": strong,
            "topic": topic,
        }
        self._entries[topic].append(entry)
        self._tokens[token] = entry
        return token

    def unsubscribe(self, token: int) -> bool:
        entry = self._tokens.pop(token, None)
        if entry is None:
            return False
        topic = entry["topic"]
        entries = self._entries.get(topic)
        if entries is not None:
            remaining = [e for e in entries if e["token"] != token]
            if remaining:
                self._entries[topic] = remaining
            else:
                self._entries.pop(topic, None)
        return True

    def emit(self, topic: str, *args, **kwargs) -> dict:
        alive = self._prune(topic)
        snapshot = sorted(alive, key=lambda e: e["token"])
        delivered = 0
        failed: list[int] = []
        for entry in snapshot:
            token = entry["token"]
            if token not in self._tokens:
                continue
            cb = self._resolve(entry)
            if cb is None:
                continue
            try:
                cb(*args, **kwargs)
            except Exception:
                failed.append(token)
            else:
                delivered += 1
        return {"delivered": delivered, "failed": failed}

    def subscriber_count(self, topic: str) -> int:
        return len(self._prune(topic))

    def live_topics(self) -> list[str]:
        result = []
        for topic in list(self._entries.keys()):
            if self._prune(topic):
                result.append(topic)
        return sorted(result)


def create_weak_event_bus() -> "WeakEventBus":
    return WeakEventBus()
''',
        "test_code": r'''import gc


class _Receiver:
    def __init__(self, name, log):
        self.name = name
        self.log = log

    def on(self, *args, **kwargs):
        self.log.append((self.name, args, kwargs))


class _CallableObj:
    def __init__(self):
        self.calls = 0

    def __call__(self, *args):
        self.calls += 1


class _SlottedCallable:
    __slots__ = ("hits",)

    def __init__(self):
        self.hits = 0

    def __call__(self, x):
        self.hits += x


def run_basic_tests(func):
    bus = func()
    seen = []

    def a(*args, **kwargs):
        seen.append(("a", args, kwargs))

    def b(*args, **kwargs):
        seen.append(("b", args, kwargs))

    t1 = bus.subscribe("news", a)
    t2 = bus.subscribe("news", b)
    t3 = bus.subscribe("sports", a)
    assert (t1, t2, t3) == (1, 2, 3)
    assert bus.subscribe("news", a) == t1
    assert bus.subscribe("news", b) == t2
    assert bus.subscriber_count("news") == 2

    res = bus.emit("news", 5, k=7)
    assert res == {"delivered": 2, "failed": []}
    assert seen == [("a", (5,), {"k": 7}), ("b", (5,), {"k": 7})]
    assert bus.live_topics() == ["news", "sports"]
    assert bus.subscriber_count("unknown") == 0
    assert bus.emit("unknown") == {"delivered": 0, "failed": []}

    t4 = bus.subscribe("misc", a)
    assert t4 == 4
    assert bus.unsubscribe(t1) is True
    assert bus.unsubscribe(t1) is False
    seen.clear()
    assert bus.emit("news", 1) == {"delivered": 1, "failed": []}
    assert seen == [("b", (1,), {})]
    assert bus.emit("sports") == {"delivered": 1, "failed": []}


def run_edge_tests(func):
    # 参数校验
    bus = func()
    for bad_topic in ("", None, 123):
        try:
            bus.subscribe(bad_topic, lambda: None)
        except (ValueError, TypeError):
            pass
        else:
            raise AssertionError("非法 topic 必须报错")
    try:
        bus.subscribe("t", 123)
    except TypeError:
        pass
    else:
        raise AssertionError("非 callable 必须抛出 TypeError")

    # 绑定方法弱引用、去重与自动清理
    log = []
    r1 = _Receiver("r1", log)
    t1 = bus.subscribe("t", r1.on)
    assert t1 == 1 and bus.subscriber_count("t") == 1
    assert bus.subscribe("t", r1.on) == t1
    assert bus.emit("t", 1, x=2) == {"delivered": 1, "failed": []}
    assert log == [("r1", (1,), {"x": 2})]
    del r1
    gc.collect()
    assert bus.subscriber_count("t") == 0
    assert bus.emit("t", 2) == {"delivered": 0, "failed": []}

    # 弱引用已失效但尚未惰性清理时 unsubscribe 仍返回 True
    r2 = _Receiver("r2", log)
    t2 = bus.subscribe("t2", r2.on)
    del r2
    gc.collect()
    assert bus.unsubscribe(t2) is True
    assert bus.unsubscribe(t2) is False

    # 强引用回调与不可弱引用可调用对象
    def strong_cb(x):
        log.append(("strong", x))

    ts = bus.subscribe("s", strong_cb, weak=False)
    del strong_cb
    gc.collect()
    assert bus.emit("s", 9) == {"delivered": 1, "failed": []}
    assert ("strong", 9) in log
    assert bus.unsubscribe(ts) is True

    sc = _SlottedCallable()
    tm = bus.subscribe("slot", sc, weak=True)
    assert bus.subscriber_count("slot") == 1
    assert bus.emit("slot", 5) == {"delivered": 1, "failed": []}
    assert sc.hits == 5 and bus.unsubscribe(tm) is True

    # 可调用对象弱引用
    co = _CallableObj()
    tc = bus.subscribe("co", co)
    assert bus.subscriber_count("co") == 1
    del co
    gc.collect()
    assert bus.subscriber_count("co") == 0

    # 异常隔离：记录失败 token 并继续调用后续回调
    bus2 = func()
    events = []

    def bad(x):
        events.append("bad")
        raise ValueError("boom")

    def good(x):
        events.append(("good", x))

    tb = bus2.subscribe("e", bad)
    tg = bus2.subscribe("e", good)
    assert bus2.emit("e", 5) == {"delivered": 1, "failed": [tb]}
    assert events == ["bad", ("good", 5)]

    # emit 期间取消订阅与新增订阅
    bus3 = func()
    calls = []
    holder = {}

    def first():
        calls.append("first")
        bus3.unsubscribe(holder["second"])
        holder["third"] = bus3.subscribe("t", third)

    def second():
        calls.append("second")

    def third():
        calls.append("third")

    bus3.subscribe("t", first)
    holder["second"] = bus3.subscribe("t", second)
    assert bus3.emit("t") == {"delivered": 1, "failed": []}
    assert calls == ["first"]
    assert bus3.emit("t") == {"delivered": 2, "failed": []}
    assert calls == ["first", "first", "third"]

    # 重入 emit
    bus4 = func()
    seq = []

    def inner_cb():
        seq.append("inner")

    def outer_cb():
        seq.append("outer-start")
        r = bus4.emit("inner")
        seq.append(("inner-res", r["delivered"]))
        seq.append("outer-end")

    bus4.subscribe("inner", inner_cb)
    bus4.subscribe("outer", outer_cb)
    assert bus4.emit("outer") == {"delivered": 1, "failed": []}
    assert seq == ["outer-start", "inner", ("inner-res", 1), "outer-end"]
    assert bus4.live_topics() == ["inner", "outer"]


def run_perf_test(func):
    import time
    import tracemalloc

    bus = func()
    topics = [f"t{i}" for i in range(30)]
    keep = []
    for i in range(1500):
        cb = lambda *a, **k: None
        keep.append(cb)
        bus.subscribe(topics[i % 30], cb)
    t0 = time.perf_counter()
    delivered = 0
    for tp in topics:
        delivered += bus.emit(tp)["delivered"]
    dt = time.perf_counter() - t0
    assert delivered == 1500
    assert dt < 1.0, f"too slow: {dt:.3f}s"

    class _Node:
        def __init__(self):
            self.v = 1

        def cb(self):
            pass

    temp_bus = func()
    nodes = [_Node() for _ in range(800)]
    for i, nd in enumerate(nodes):
        temp_bus.subscribe(f"w{i % 20}", nd.cb)
    assert len(temp_bus.live_topics()) == 20
    del nodes, nd
    gc.collect()
    assert temp_bus.live_topics() == []
    assert temp_bus.subscriber_count("w0") == 0

    tracemalloc.start()
    try:
        bus2 = func()
        keep2 = []
        for i in range(400):
            cb = lambda *a, **k: None
            keep2.append(cb)
            bus2.subscribe(f"m{i % 10}", cb)
        _ = bus2.emit("m0")
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert peak < 24 * 1024 * 1024, f"peak memory too high: {peak}"
''',
    },
    {
        "id": "ADV_10",
        "category": "Adversarial",
        "difficulty": "Extreme",
        "title": "循环引用回收与复活终结",
        "entry_point": "simulate_gc_cycle",
        "prompt": r'''请仅使用 Python 3.10+ 标准库实现模拟「引用计数 + 标记回收循环引用 + 终结器复活」两阶段回收过程的函数：
`def simulate_gc_cycle(root_ids: set[str], nodes: dict[str, dict]) -> dict:`

【输入】
- `nodes`：`对象 id -> {"refs": list[str], "finalizer": bool, "resurrect": bool}`。`refs` 中每个元素代表一条指向目标对象的强引用（重复出现的同一 id 记多条引用；指向不存在对象的悬空引用忽略）；`finalizer`、`resurrect` 缺省视为 `False`。不得修改传入的 `nodes`。
- `root_ids`：外部根对象 id 集合；不在 `nodes` 中的根 id 忽略。每个根对象额外具有 1 个外部引用。

【两阶段回收规则】
1. **引用计数级联阶段**：每个存活对象的引用计数 = 指向它的内部引用条数 + （若为根对象则为 1）。反复取出当前引用计数为 0 且 `id` 字典序最小的对象回收之：记录回收事件并使其所有出边失效，若目标对象引用计数减为 0 则进入待回收集合。该阶段的对象直接回收，**不触发 `resurrect` 复活**。
2. **循环引用 GC 阶段**：对引用计数阶段后仍存活的对象，计算从当前根集合出发沿出边可达的对象集合；不可达的对象为垃圾候选。
   - 若垃圾候选中某对象 `finalizer == True` 且 `resurrect == True`，则它触发复活：该对象本身以及从它出发沿出边可达的所有不可达对象（即本次原本会被 GC 回收的对象）全部获救；
   - 其余垃圾对象按 `id` 字典序升序回收记录（标记为 GC 阶段）；获救对象存活并加入下一次回收的根集合。
3. 返回 `{"alive": list[str], "freed": list[dict], "rescued": list[str], "roots_after": list[str]}`：
   - `alive`：回收结束后仍存活的对象 id，按字典序升序；
   - `freed`：按实际回收顺序列出 `{"id": id, "phase": "refcount"|"gc", "finalizer": bool}`（先引用计数阶段，后 GC 阶段；各自阶段内按上述规则排序）；
   - `rescued`：本次被复活机制救下的对象 id（仅包含原本不可达的对象），按字典序升序；
   - `roots_after`：回收后根集合（原有效根 ∪ 触发复活的对象），按字典序升序。
''',
        "buggy_code": "",
        "reference_solution": r'''import heapq


def simulate_gc_cycle(root_ids: set[str], nodes: dict[str, dict]) -> dict:
    if not nodes:
        return {"alive": [], "freed": [], "rescued": [], "roots_after": []}

    graph: dict[str, list[str]] = {
        nid: list(info.get("refs") or []) for nid, info in nodes.items()
    }
    finalizer = {nid: bool(info.get("finalizer", False)) for nid, info in nodes.items()}
    resurrect = {nid: bool(info.get("resurrect", False)) for nid, info in nodes.items()}
    valid_roots = {r for r in root_ids if r in nodes}

    refcount = {nid: (1 if nid in valid_roots else 0) for nid in nodes}
    for targets in graph.values():
        for t in targets:
            if t in refcount:
                refcount[t] += 1

    freed_entries: list[dict] = []
    freed_set: set[str] = set()
    heap = [nid for nid, rc in refcount.items() if rc == 0]
    heapq.heapify(heap)

    while heap:
        nid = heapq.heappop(heap)
        if nid in freed_set:
            continue
        freed_set.add(nid)
        freed_entries.append(
            {"id": nid, "phase": "refcount", "finalizer": finalizer[nid]}
        )
        for t in graph[nid]:
            if t in refcount and t not in freed_set:
                refcount[t] -= 1
                if refcount[t] == 0:
                    heapq.heappush(heap, t)

    alive_set = set(nodes) - freed_set

    reachable: set[str] = set()
    stack = [r for r in valid_roots if r in alive_set]
    while stack:
        x = stack.pop()
        if x in reachable:
            continue
        reachable.add(x)
        for t in graph[x]:
            if t in alive_set and t not in reachable:
                stack.append(t)

    unreachable = alive_set - reachable
    resurrecting = {nid for nid in unreachable if finalizer[nid] and resurrect[nid]}

    rescued: set[str] = set()
    stack = list(resurrecting)
    while stack:
        x = stack.pop()
        if x in rescued:
            continue
        rescued.add(x)
        for t in graph[x]:
            if t in unreachable and t not in rescued:
                stack.append(t)

    garbage = unreachable - rescued
    for nid in sorted(garbage):
        freed_set.add(nid)
        freed_entries.append(
            {"id": nid, "phase": "gc", "finalizer": finalizer[nid]}
        )

    alive_after = alive_set - garbage
    return {
        "alive": sorted(alive_after),
        "freed": freed_entries,
        "rescued": sorted(rescued),
        "roots_after": sorted(valid_roots | resurrecting),
    }
''',
        "test_code": r'''def _node(refs, finalizer=False, resurrect=False):
    return {"refs": list(refs), "finalizer": finalizer, "resurrect": resurrect}


def run_basic_tests(func):
    nodes = {
        "a": _node(["b", "c"]),
        "b": _node([]),
        "c": _node([]),
        "d": _node([]),
        "e": _node(["f"]),
        "f": _node(["e"]),
    }
    out = func({"a"}, nodes)
    assert out["alive"] == ["a", "b", "c"]
    assert out["rescued"] == [] and out["roots_after"] == ["a"]
    assert out["freed"] == [
        {"id": "d", "phase": "refcount", "finalizer": False},
        {"id": "e", "phase": "gc", "finalizer": False},
        {"id": "f", "phase": "gc", "finalizer": False},
    ]

    nodes2 = {
        "r": _node(["x"]),
        "x": _node([]),
        "y": _node(["z"]),
        "z": _node([]),
    }
    out2 = func({"r"}, nodes2)
    assert out2["alive"] == ["r", "x"] and out2["rescued"] == [] and out2["roots_after"] == ["r"]
    assert out2["freed"] == [
        {"id": "y", "phase": "refcount", "finalizer": False},
        {"id": "z", "phase": "refcount", "finalizer": False},
    ]


def run_edge_tests(func):
    assert func(set(), {}) == {"alive": [], "freed": [], "rescued": [], "roots_after": []}
    assert func({"ghost"}, {}) == {"alive": [], "freed": [], "rescued": [], "roots_after": []}

    # 重复引用计数 + 悬空引用 + 未知根
    nodes = {
        "y": _node(["z", "z", "ghost"]),
        "z": _node(["ghost2"]),
        "root": _node(["ghost3"]),
    }
    snap = {k: {"refs": list(v["refs"]), "finalizer": v["finalizer"], "resurrect": v["resurrect"]} for k, v in nodes.items()}
    out = func({"root", "missing"}, nodes)
    assert out["freed"] == [
        {"id": "y", "phase": "refcount", "finalizer": False},
        {"id": "z", "phase": "refcount", "finalizer": False},
    ]
    assert out["alive"] == ["root"] and out["roots_after"] == ["root"]
    assert nodes == snap

    # 自环：普通回收 / 终结但不复活 / 终结且复活
    assert func(set(), {"s": _node(["s"])}) == {
        "alive": [],
        "freed": [{"id": "s", "phase": "gc", "finalizer": False}],
        "rescued": [],
        "roots_after": [],
    }
    assert func(set(), {"s": _node(["s"], finalizer=True)}) == {
        "alive": [],
        "freed": [{"id": "s", "phase": "gc", "finalizer": True}],
        "rescued": [],
        "roots_after": [],
    }
    assert func(set(), {"s": _node(["s"], finalizer=True, resurrect=True)}) == {
        "alive": ["s"],
        "freed": [],
        "rescued": ["s"],
        "roots_after": ["s"],
    }
    # 仅 resurrect=True 但无 finalizer 不复活
    out_nf = func(set(), {"s": _node(["s"], finalizer=False, resurrect=True)})
    assert out_nf["alive"] == [] and out_nf["freed"] == [{"id": "s", "phase": "gc", "finalizer": False}]

    # 复活联通子图；指向复活对象的其它孤立引用者仍被回收
    nodes2 = {
        "r": _node([]),
        "a": _node(["b", "c"], finalizer=True, resurrect=True),
        "b": _node(["a"]),
        "c": _node([]),
        "d": _node(["a"]),
        "e": _node(["e"]),
    }
    out2 = func({"r"}, nodes2)
    assert out2["alive"] == ["a", "b", "c", "r"]
    assert out2["rescued"] == ["a", "b", "c"]
    assert out2["roots_after"] == ["a", "r"]
    assert out2["freed"] == [
        {"id": "d", "phase": "refcount", "finalizer": False},
        {"id": "e", "phase": "gc", "finalizer": False},
    ]

    # 多个复活源处在各自循环中并共享子图
    nodes3 = {
        "p": _node(["q", "q0"], finalizer=True, resurrect=True),
        "q0": _node(["p"]),
        "w": _node(["v", "w0"], finalizer=True, resurrect=True),
        "w0": _node(["w"]),
        "q": _node([]),
        "v": _node(["q"]),
        "g": _node(["g", "q"]),
    }
    out3 = func(set(), nodes3)
    assert out3["rescued"] == ["p", "q", "q0", "v", "w", "w0"]
    assert out3["roots_after"] == ["p", "w"]
    assert out3["alive"] == ["p", "q", "q0", "v", "w", "w0"]
    assert out3["freed"] == [{"id": "g", "phase": "gc", "finalizer": False}]

    # 引用计数级联顺序：按当前最小 id 出堆
    nodes4 = {
        "a": _node(["c"]),
        "b": _node(["c"]),
        "c": _node([]),
        "d": _node(["a"]),
    }
    out4 = func(set(), nodes4)
    assert out4["freed"] == [
        {"id": "b", "phase": "refcount", "finalizer": False},
        {"id": "d", "phase": "refcount", "finalizer": False},
        {"id": "a", "phase": "refcount", "finalizer": False},
        {"id": "c", "phase": "refcount", "finalizer": False},
    ]


def run_perf_test(func):
    import time
    import tracemalloc

    nodes = {}
    n_reach = 8000
    for i in range(n_reach):
        nid = f"r{i:05d}"
        nxt = [f"r{i + 1:05d}"] if i + 1 < n_reach else []
        nodes[nid] = _node(nxt)
    for i in range(4000):
        a = f"g{i:05d}a"
        b = f"g{i:05d}b"
        nodes[a] = _node([b])
        nodes[b] = _node([a])
    for i in range(1000):
        a = f"k{i:05d}a"
        b = f"k{i:05d}b"
        nodes[a] = _node([b], finalizer=True, resurrect=True)
        nodes[b] = _node([a])

    t0 = time.perf_counter()
    out = func({"r00000"}, nodes)
    dt = time.perf_counter() - t0
    assert len(out["alive"]) == 10000
    assert len(out["rescued"]) == 2000
    assert len(out["freed"]) == 8000
    assert len(out["roots_after"]) == 1001
    assert out["alive"][0] == "k00000a" and out["alive"][-1] == "r07999"
    assert dt < 0.8, f"too slow: {dt:.3f}s"

    small = {}
    for i in range(800):
        small[f"r{i:05d}"] = _node([f"r{i + 1:05d}"] if i + 1 < 800 else [])
    for i in range(600):
        small[f"g{i:03d}a"] = _node([f"g{i:03d}b"])
        small[f"g{i:03d}b"] = _node([f"g{i:03d}a"])

    tracemalloc.start()
    try:
        out2 = func({"r00000"}, small)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert len(out2["alive"]) == 800 and len(out2["freed"]) == 1200
    assert peak < 32 * 1024 * 1024, f"peak memory too high: {peak}"
''',
    },
]
