# WorkBuddy 答案汇总

> 本文档由 `答卷/workbuddy/` 下 40 个最终 `.py` 文件自动汇总生成，代码与逐题文件完全一致。
> 每题以「题号 + 完整代码块」排列，可直接由收卷脚本提取。

共 40 题。

## ADV_01（对抗专题）

```python
import asyncio
from typing import Awaitable, Callable


async def run_singleflight_batch(
    requests: list[str],
    loader: Callable[[str], Awaitable[object]],
    max_inflight: int = 8,
) -> list[dict]:
    if max_inflight <= 0:
        raise ValueError("max_inflight must be positive")
    if not requests:
        return []

    sem = asyncio.Semaphore(max_inflight)
    tasks: dict[str, asyncio.Task] = {}

    async def one(key: str):
        async with sem:
            return await loader(key)

    # One task per unique key (single-flight), created in first-appearance order.
    for key in requests:
        if key not in tasks:
            tasks[key] = asyncio.ensure_future(one(key))

    # Await every unique task, capturing result or exception without retry.
    outcomes: dict[str, dict] = {}
    for key, task in tasks.items():
        try:
            value = await task
            outcomes[key] = {"key": key, "ok": True, "value": value}
        except Exception as exc:  # noqa: BLE001 - propagate as error record
            outcomes[key] = {"key": key, "ok": False, "error": type(exc).__name__}

    return [dict(outcomes[key]) for key in requests]
```

## ADV_02（对抗专题）

```python
import threading
from concurrent.futures import ThreadPoolExecutor


def run_parallel_transfers(
    accounts: dict[str, int],
    transfers: list[dict],
    workers: int = 4,
) -> dict:
    if workers < 1:
        raise ValueError("workers must be >= 1")

    balances = dict(accounts)  # copy; never mutate input
    lock = threading.Lock()
    succeeded = []
    rejected = []

    def process(tr):
        tid = tr.get("id")
        src = tr.get("from")
        dst = tr.get("to")
        amount = tr.get("amount")
        with lock:
            # Fixed-priority validation, first hit wins.
            if src not in balances or dst not in balances:
                reason = "UNKNOWN_ACCOUNT"
            elif not isinstance(amount, int) or isinstance(amount, bool) or amount <= 0:
                reason = "INVALID_AMOUNT"
            elif src == dst:
                reason = "SELF_TRANSFER"
            elif balances[src] < amount:
                reason = "INSUFFICIENT_FUNDS"
            else:
                reason = None
            if reason is not None:
                return ("reject", tid, reason)
            balances[src] -= amount
            balances[dst] += amount
            return ("ok", tid, None)

    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(process, transfers))

    for status, tid, reason in results:
        if status == "ok":
            succeeded.append(tid)
        else:
            rejected.append({"id": tid, "reason": reason})

    succeeded.sort()
    rejected.sort(key=lambda x: x["id"])
    return {"balances": balances, "succeeded": succeeded, "rejected": rejected}
```

## ADV_03（对抗专题）

```python
import asyncio
from collections import deque


class FairRWLock:
    def __init__(self):
        self._readers = 0
        self._writer = False
        # queue items: (kind, future) where kind in {"R", "W"}
        self._queue = deque()
        self._read_owner = {}   # asyncio task -> bool (read held)
        self._write_owner = {}  # asyncio task -> bool

    def _has_writer_waiting(self):
        return any(k == "W" for k, _ in self._queue)

    def _grant_waiters(self):
        """Grant queued waiters in FIFO order. No await points in here."""
        if self._writer:
            return
        while self._queue:
            kind, fut = self._queue[0]
            if kind == "W":
                # Writer must wait for all active readers to drain.
                if self._readers == 0:
                    self._queue.popleft()
                    self._writer = True
                    if not fut.done():
                        fut.set_result(None)
                return
            # Head is a reader: grant the consecutive leading batch of readers
            # (up to the next writer). Readers already queued ahead of a writer
            # are never starved; new readers arriving after a writer always
            # enqueue behind it via acquire_read's fast-path check.
            while self._queue and self._queue[0][0] == "R":
                _, rfut = self._queue.popleft()
                self._readers += 1
                if not rfut.done():
                    rfut.set_result(None)
            # If the next head is a writer, it can only proceed once readers
            # drain (handled on release_read).
            if self._queue and self._queue[0][0] == "W":
                return

    async def _wait_enqueue(self, kind):
        loop = asyncio.get_event_loop()
        fut = loop.create_future()
        item = (kind, fut)
        self._queue.append(item)
        self._grant_waiters()
        granted = False
        try:
            await fut
            granted = True
            return item
        except asyncio.CancelledError:
            # If already granted but cancellation arrived before resumption,
            # return the lock/count instead of leaking it.
            if granted or fut.done():
                if kind == "R":
                    self._readers = max(0, self._readers - 1)
                else:
                    self._writer = False
            else:
                try:
                    self._queue.remove(item)
                except ValueError:
                    pass
            self._grant_waiters()
            raise

    async def acquire_read(self):
        task = asyncio.current_task()
        if task in self._read_owner or task in self._write_owner:
            raise RuntimeError("lock already held by this task")
        # Fast path: no writer active/waiting and queue empty.
        if not self._writer and not self._has_writer_waiting() and not self._queue:
            self._readers += 1
            self._read_owner[task] = True
            return
        await self._wait_enqueue("R")
        # Granted: record ownership. (If cancelled right after grant, we still
        # reach here or the runtime raises before; handled below.)
        self._read_owner[task] = True

    async def acquire_write(self):
        task = asyncio.current_task()
        if task in self._write_owner or task in self._read_owner:
            raise RuntimeError("lock already held by this task")
        if not self._writer and self._readers == 0 and not self._queue:
            self._writer = True
            self._write_owner[task] = True
            return
        await self._wait_enqueue("W")
        self._write_owner[task] = True

    def release_read(self):
        task = asyncio.current_task()
        if not self._read_owner.pop(task, False):
            raise RuntimeError("read lock not held by this task")
        if self._readers <= 0:
            raise RuntimeError("read count corrupted")
        self._readers -= 1
        self._grant_waiters()

    def release_write(self):
        task = asyncio.current_task()
        if not self._write_owner.pop(task, False):
            raise RuntimeError("write lock not held by this task")
        self._writer = False
        self._grant_waiters()


def create_fair_rwlock() -> "FairRWLock":
    return FairRWLock()
```

## ADV_04（对抗专题）

```python
def _crc8_atm(data: bytes) -> int:
    crc = 0x00
    for byte in data:
        crc ^= byte
        for _ in range(8):
            if crc & 0x80:
                crc = ((crc << 1) ^ 0x07) & 0xFF
            else:
                crc = (crc << 1) & 0xFF
    return crc


def decode_telemetry_frames(data: bytes) -> list[dict]:
    if not data:
        return []
    frames = []
    pos = 0
    n = len(data)
    while pos < n:
        frame_start = pos
        if pos + 2 > n:
            raise ValueError("insufficient bytes for header")
        h = (data[pos] << 8) | data[pos + 1]
        pos += 2
        if (h >> 12) & 0xF != 0xA:
            raise ValueError("bad signature")
        channel = (h >> 9) & 0x7
        count = (h >> 4) & 0x1F
        flags = h & 0xF
        if flags & 0b1100:
            raise ValueError("invalid flags")
        signed = bool(flags & 0x2)
        differential = bool(flags & 0x1)

        if channel <= 2:
            width = 8
        elif channel <= 5:
            width = 12
        else:
            width = 16

        total_bits = count * width
        nbytes = (total_bits + 7) // 8
        if pos + nbytes + 1 > n:
            raise ValueError("insufficient bytes for readings/crc")
        payload = data[pos:pos + nbytes]
        pos += nbytes
        crc_byte = data[pos]
        pos += 1

        # CRC covers header + readings, i.e. frame_start up to the CRC byte.
        if _crc8_atm(data[frame_start:pos - 1]) != crc_byte:
            raise ValueError("crc mismatch")

        # Read count values MSB-first from the bit stream.
        raw_values = []
        bit_pos = 0
        for _ in range(count):
            val = 0
            for _ in range(width):
                byte_idx = bit_pos // 8
                bit_idx = 7 - (bit_pos % 8)
                bit = (payload[byte_idx] >> bit_idx) & 1
                val = (val << 1) | bit
                bit_pos += 1
            raw_values.append(val)

        # Padding bits (after last reading, up to byte boundary) must be zero.
        if bit_pos < total_bits + (8 - total_bits % 8) % 8:
            pad_end = total_bits + (8 - total_bits % 8) % 8
            for bp in range(bit_pos, pad_end):
                byte_idx = bp // 8
                bit_idx = 7 - (bp % 8)
                if (payload[byte_idx] >> bit_idx) & 1:
                    raise ValueError("nonzero padding bits")

        # Sign extension.
        def to_signed(v):
            if signed and v >= (1 << (width - 1)):
                return v - (1 << width)
            return v

        decoded = []
        prev = 0
        for i, rv in enumerate(raw_values):
            sv = to_signed(rv)
            if differential and i > 0:
                sv = prev + sv
            decoded.append(sv)
            prev = sv

        frames.append({"channel": channel, "values": decoded})
    return frames
```

## ADV_05（对抗专题）

```python
def _checksum_ok(header: bytes) -> bool:
    total = 0
    for i in range(0, len(header), 2):
        total += (header[i] << 8) | header[i + 1]
    while total >> 16:
        total = (total & 0xFFFF) + (total >> 16)
    return total == 0xFFFF


def reassemble_ipv4_packets(packets: list[bytes]) -> list[dict]:
    groups = {}  # key -> list of (offset, payload, MF)

    for pkt in packets:
        if len(pkt) < 20:
            continue
        first = pkt[0]
        version = first >> 4
        ihl = first & 0xF
        if version != 4 or not (5 <= ihl <= 15):
            continue
        hlen = ihl * 4
        if hlen > len(pkt):
            continue
        total_length = (pkt[2] << 8) | pkt[3]
        if not (hlen <= total_length <= len(pkt)):
            continue
        header = pkt[:hlen]
        if not _checksum_ok(header):
            continue
        frag_field = (pkt[6] << 8) | pkt[7]
        if frag_field & 0x8000:  # reserved bit must be 0
            continue
        mf = bool(frag_field & 0x2000)
        offset = (frag_field & 0x1FFF) * 8
        proto = pkt[9]
        ident = (pkt[4] << 8) | pkt[5]
        src = ".".join(str(b) for b in pkt[12:16])
        dst = ".".join(str(b) for b in pkt[16:20])
        payload = pkt[hlen:total_length]

        if not mf and offset == 0:
            # Complete unfragmented datagram - unique by itself.
            key = (src, dst, proto, ident)
            groups.setdefault(key, []).append((0, payload, 0, True))
            continue

        # Fragment validity.
        if mf and len(payload) % 8 != 0:
            continue
        if len(payload) == 0:
            continue
        if offset + len(payload) > 65535:
            continue
        key = (src, dst, proto, ident)
        groups.setdefault(key, []).append((offset, payload, 1 if mf else 0, False))

    results = []
    for key in sorted(groups):
        frags = groups[key]
        src, dst, proto, ident = key
        complete = [f for f in frags if f[3]]  # unfragmented
        if complete:
            if len(frags) == 1:
                results.append({
                    "src": src, "dst": dst, "proto": proto,
                    "id": ident, "payload": complete[0][1],
                })
            continue

        pieces = [(f[0], f[1], f[2]) for f in frags]
        # Exactly one tail (MF==0).
        tails = [p for p in pieces if p[2] == 0]
        if len(tails) != 1:
            continue
        tail = tails[0]
        tail_end = tail[0] + len(tail[1])
        # Sort by offset; check start at 0, no overlap, no gap, no overrun.
        pieces.sort(key=lambda x: x[0])
        if pieces[0][0] != 0:
            continue
        cursor = 0
        buffer = bytearray()
        valid = True
        for off, data, mf in pieces:
            if off != cursor:
                valid = False
                break
            if off + len(data) > tail_end:
                valid = False
                break
            buffer.extend(data)
            cursor = off + len(data)
        if not valid or cursor != tail_end:
            continue
        results.append({
            "src": src, "dst": dst, "proto": proto,
            "id": ident, "payload": bytes(buffer[:tail_end]),
        })
    return results
```

## ADV_06（对抗专题）

```python
def encode_bfloat16_stream(raw: bytes, mode: str = "rne") -> bytes:
    if mode not in ("rne", "rtz"):
        raise ValueError("unsupported mode")
    if len(raw) % 4 != 0:
        raise ValueError("raw length must be a multiple of 4")
    if not raw:
        return b""

    out = bytearray()
    for i in range(0, len(raw), 4):
        u = (raw[i] << 24) | (raw[i + 1] << 16) | (raw[i + 2] << 8) | raw[i + 3]
        sign = (u >> 31) & 0x1
        exp = (u >> 23) & 0xFF
        mant = u & 0x7FFFFF

        # NaN: exponent all ones and nonzero mantissa -> canonical 0x7FC0
        if exp == 0xFF and mant != 0:
            out.extend((0x7FC0).to_bytes(2, "big"))
            continue
        # Infinity
        if exp == 0xFF and mant == 0:
            val = 0x7F80 if sign == 0 else 0xFF80
            out.extend(val.to_bytes(2, "big"))
            continue
        # Zero
        if u & 0x7FFFFFFF == 0:
            val = 0x0000 if sign == 0 else 0x8000
            out.extend(val.to_bytes(2, "big"))
            continue

        hi = u >> 16
        if mode == "rtz":
            out.extend((hi & 0xFFFF).to_bytes(2, "big"))
            continue

        lo = u & 0xFFFF
        if lo > 0x8000 or (lo == 0x8000 and (hi & 1)):
            hi += 1
        hi &= 0xFFFF
        abs_hi = hi & 0x7FFF
        if abs_hi > 0x7F7F:
            hi = 0x7F80 if sign == 0 else 0xFF80
        out.extend(hi.to_bytes(2, "big"))
    return bytes(out)
```

## ADV_07（对抗专题）

```python
import re

_DRIVE = re.compile(r"^[A-Za-z]:")


def _syntax_check(path):
    """Return (parts, reason). parts is normalized component list."""
    if not isinstance(path, str) or path == "" or "\x00" in path or "\\" in path:
        return None, "INVALID_PATH"
    if path.startswith("/") or _DRIVE.match(path):
        return None, "INVALID_PATH"
    parts = path.split("/")
    for p in parts:
        if p == "..":
            return None, "PATH_TRAVERSAL"
    norm = [p for p in parts if p not in ("", ".")]
    if not norm:
        return None, "INVALID_PATH"
    return norm, None


def validate_archive_manifest(entries: list[dict]) -> dict:
    # vfs: path tuple -> {"type": "dir"|"file"|"symlink", "implicit": bool, "target": tuple}
    vfs = {}
    accepted = []
    rejected = []

    def resolve_parent(parts, depth=0):
        """Resolve all path components including parent symlinks.
        Returns (resolved_tuple, reason). Creates implicit dirs only on success."""
        resolved = []
        created = []
        for idx, comp in enumerate(parts):
            is_last = idx == len(parts) - 1
            key = tuple(resolved + [comp])
            node = vfs.get(key)
            if node is not None and node["type"] == "symlink":
                # Follow symlink (only meaningful for parent components).
                tgt = node["target"]
                new_parts = list(tgt)
                # Re-resolve base + link target + remaining components.
                remaining = parts[idx + 1:]
                combined = list(resolved) + new_parts + remaining
                if depth + 1 > 40:
                    return None, "SYMLINK_LOOP", created
                return resolve_parent(combined, depth + 1)
            if node is not None and node["type"] == "file":
                if not is_last:
                    return None, "NOT_A_DIRECTORY", created
            if node is None:
                if is_last:
                    resolved.append(comp)
                else:
                    resolved.append(comp)
                    vfs[tuple(resolved)] = {"type": "dir", "implicit": True}
                    created.append(tuple(resolved))
            else:
                resolved.append(comp)
        return tuple(resolved), None, created

    def rollback(created):
        for key in created:
            node = vfs.get(key)
            if node is not None and node.get("implicit"):
                del vfs[key]

    for idx, entry in enumerate(entries):
        kind = entry.get("kind")
        if kind not in ("file", "dir", "symlink", "hardlink"):
            raise ValueError("invalid kind")

        parts, reason = _syntax_check(entry.get("path"))
        if reason:
            rejected.append({"index": idx, "reason": reason})
            continue

        resolved, reason, created = resolve_parent(parts)
        if reason:
            rollback(created)
            rejected.append({"index": idx, "reason": reason})
            continue

        full = resolved
        existing = vfs.get(full)

        if kind == "symlink":
            target = entry.get("target")
            ok = (
                isinstance(target, str) and target != ""
                and "\x00" not in target and "\\" not in target
                and not target.startswith("/") and not _DRIVE.match(target)
            )
            if not ok:
                rollback(created)
                rejected.append({"index": idx, "reason": "INVALID_PATH"})
                continue
            # Lexically normalize target relative to symlink's directory.
            base = list(full[:-1])
            stack = list(base)
            escaping = False
            for seg in target.split("/"):
                if seg in ("", "."):
                    continue
                if seg == "..":
                    if stack:
                        stack.pop()
                    else:
                        escaping = True
                        break
                else:
                    stack.append(seg)
            if escaping:
                rollback(created)
                rejected.append({"index": idx, "reason": "SYMLINK_ESCAPE"})
                continue
            if existing is not None:
                rollback(created)
                rejected.append({"index": idx, "reason": "DUPLICATE"})
                continue
            vfs[full] = {"type": "symlink", "target": tuple(stack), "implicit": False}
            accepted.append("/".join(full))

        elif kind == "hardlink":
            target = entry.get("target")
            tparts, treason = _syntax_check(target)
            if treason:
                rollback(created)
                rejected.append({"index": idx, "reason": "DANGLING_HARDLINK"})
                continue
            tresolved, rreason, tcreated = resolve_parent(tparts)
            if rreason:
                rollback(tcreated); rollback(created)
                rejected.append({"index": idx, "reason": "DANGLING_HARDLINK"})
                continue
            tnode = vfs.get(tresolved)
            if tnode is None or tnode["type"] != "file":
                rollback(tcreated); rollback(created)
                rejected.append({"index": idx, "reason": "DANGLING_HARDLINK"})
                continue
            if existing is not None:
                rollback(created)
                rejected.append({"index": idx, "reason": "DUPLICATE"})
                continue
            vfs[full] = {"type": "file", "implicit": False}
            accepted.append("/".join(full))

        elif kind == "dir":
            if existing is not None:
                if existing["type"] == "dir" and existing.get("implicit"):
                    existing["implicit"] = False
                    accepted.append("/".join(full))
                else:
                    rollback(created)
                    rejected.append({"index": idx, "reason": "DUPLICATE"})
            else:
                vfs[full] = {"type": "dir", "implicit": False}
                accepted.append("/".join(full))

        else:  # file
            if existing is not None:
                rollback(created)
                rejected.append({"index": idx, "reason": "DUPLICATE"})
            else:
                vfs[full] = {"type": "file", "implicit": False}
                accepted.append("/".join(full))

    return {"accepted": accepted, "rejected": rejected}
```

## ADV_08（对抗专题）

```python
def _parse_class(pattern, i):
    """Parse [...] starting at pattern[i] == '['. Returns (matcher_fn, new_i)."""
    n = len(pattern)
    j = i + 1
    negate = False
    if j < n and pattern[j] == "!":
        negate = True
        j += 1
    chars = set()
    ranges = []
    first = True
    while j < n:
        ch = pattern[j]
        if ch == "]" and not first:
            if not chars and not ranges:
                raise ValueError("empty character class")
            def matcher(c, chars=frozenset(chars), ranges=tuple(ranges), negate=negate):
                inside = c in chars or any(a <= c <= b for a, b in ranges)
                return (not inside) if negate else inside
            return matcher, j + 1
        first = False
        # Parse one element (escaped or literal char).
        if ch == "\\":
            j += 1
            if j >= n:
                raise ValueError("trailing escape in class")
            elem = pattern[j]
            j += 1
        else:
            elem = ch
            j += 1
            # range a-z (dash not at class start/end)
            if j < n and pattern[j] == "-" and j + 1 < n and pattern[j + 1] != "]":
                j += 1
                hi_ch = pattern[j]
                if hi_ch == "\\":
                    j += 1
                    if j >= n:
                        raise ValueError("trailing escape in class")
                    hi_ch = pattern[j]
                j += 1
                if hi_ch < elem:
                    raise ValueError("reversed range")
                ranges.append((elem, hi_ch))
                continue
        chars.add(elem)
    raise ValueError("unterminated character class")


def _split_alts(body):
    """Split brace body on top-level unescaped commas."""
    alts = []
    cur = []
    depth = 0
    i = 0
    n = len(body)
    while i < n:
        ch = body[i]
        if ch == "\\":
            if i + 1 >= n:
                raise ValueError("trailing escape in brace")
            cur.append(body[i:i + 2]); i += 2; continue
        if ch == "{":
            depth += 1; cur.append(ch); i += 1; continue
        if ch == "}":
            depth -= 1; cur.append(ch); i += 1; continue
        if ch == "," and depth == 0:
            alts.append("".join(cur)); cur = []; i += 1; continue
        cur.append(ch); i += 1
    alts.append("".join(cur))
    return alts


def _compile(pattern):
    """Compile pattern to a list of token sequences (alternatives)."""
    def parse(seq):
        tokens = []
        i = 0
        n = len(seq)
        while i < n:
            ch = seq[i]
            if ch == "\\":
                if i + 1 >= n:
                    raise ValueError("trailing escape")
                tokens.append(("lit", seq[i + 1])); i += 2; continue
            if ch == "*":
                tokens.append(("star",)); i += 1; continue
            if ch == "?":
                tokens.append(("any",)); i += 1; continue
            if ch == "[":
                matcher, i = _parse_class(seq, i)
                tokens.append(("class", matcher)); continue
            if ch == "{":
                # find matching close brace
                depth = 1
                j = i + 1
                while j < n and depth:
                    c = seq[j]
                    if c == "\\":
                        j += 2; continue
                    if c == "{":
                        depth += 1
                    elif c == "}":
                        depth -= 1
                    j += 1
                if depth:
                    raise ValueError("unterminated brace")
                body = seq[i + 1:j - 1]
                if body == "":
                    raise ValueError("empty brace")
                alts = _split_alts(body)
                branches = [parse(alt) for alt in alts]  # each branch keeps its own token list
                tokens.append(("group", branches))
                i = j
                continue
            if ch == "}":
                raise ValueError("unmatched closing brace")
            tokens.append(("lit", ch)); i += 1
        return tokens
    return [parse(pattern)]


def _expand(tokens):
    """Expand group tokens (list of branch token-lists) into flat token variants."""
    variants = [[]]
    for tok in tokens:
        if tok[0] == "group":
            branches = tok[1]
            new = []
            for v in variants:
                for branch in branches:
                    for flat in _expand(branch):
                        new.append(v + flat)
            variants = new
        else:
            for v in variants:
                v.append(tok)
    return variants


def _match_seq(tokens, text):
    """DP match: tokens (flat, with star/any/lit/class) against entire text."""
    n, m = len(tokens), len(text)
    # dp[j] = can tokens[0..i] match text[0..j]
    dp = [False] * (m + 1)
    dp[0] = True
    for tok in tokens:
        kind = tok[0]
        ndp = [False] * (m + 1)
        if kind == "star":
            # star matches zero or more chars; prefix-OR of dp
            reach = False
            for j in range(m + 1):
                reach = reach or dp[j]
                ndp[j] = reach
        elif kind == "any":
            for j in range(1, m + 1):
                ndp[j] = dp[j - 1]
        elif kind == "lit":
            c = tok[1]
            for j in range(1, m + 1):
                ndp[j] = dp[j - 1] and text[j - 1] == c
        elif kind == "class":
            fn = tok[1]
            for j in range(1, m + 1):
                ndp[j] = dp[j - 1] and fn(text[j - 1])
        dp = ndp
    return dp[m]


def safe_glob_match(pattern: str, text: str) -> bool:
    alternatives = _compile(pattern)
    for tokens in alternatives:
        variants = _expand(tokens)
        for flat in variants:
            if _match_seq(flat, text):
                return True
    return False
```

## ADV_09（对抗专题）

```python
import types
import weakref


class WeakEventBus:
    def __init__(self):
        self._next_token = 1
        # token -> record dict
        self._records = {}
        # topic -> set of tokens
        self._topics = {}
        # (topic, dedup_key) -> token
        self._dedup = {}

    def _dedup_key(self, callback):
        # Bound method: logical identity of (__self__, __func__).
        if isinstance(callback, types.MethodType):
            return ("method", id(callback.__self__), id(callback.__func__))
        return ("obj", id(callback))

    def _make_ref(self, callback, weak):
        if not weak:
            return ("strong", callback)
        # Bound methods must use WeakMethod.
        if isinstance(callback, types.MethodType):
            return ("weakmethod", weakref.WeakMethod(callback))
        # Plain functions / lambda / callable objects: try weakref.ref, else strong.
        try:
            return ("weak", weakref.ref(callback))
        except TypeError:
            return ("strong", callback)

    def _deref(self, ref):
        kind, obj = ref
        if kind == "strong":
            return obj
        val = obj()  # weakref.ref / WeakMethod
        return val

    def _cleanup(self):
        dead = []
        for token, rec in self._records.items():
            if self._deref(rec["ref"]) is None:
                dead.append(token)
        for token in dead:
            self._remove_token(token)

    def _remove_token(self, token):
        rec = self._records.pop(token, None)
        if rec is None:
            return
        self._topics.get(rec["topic"], set()).discard(token)
        if not self._topics.get(rec["topic"]):
            self._topics.pop(rec["topic"], None)
        key = (rec["topic"], rec["dedup"])
        if self._dedup.get(key) == token:
            del self._dedup[key]

    def subscribe(self, topic: str, callback, weak: bool = True) -> int:
        if not isinstance(topic, str) or topic == "":
            raise ValueError("topic must be non-empty string")
        if not callable(callback):
            raise TypeError("callback must be callable")
        self._cleanup()
        key = (topic, self._dedup_key(callback))
        if key in self._dedup:
            return self._dedup[key]
        token = self._next_token
        self._next_token += 1
        self._records[token] = {
            "topic": topic,
            "ref": self._make_ref(callback, weak),
            "dedup": self._dedup_key(callback),
        }
        self._topics.setdefault(topic, set()).add(token)
        self._dedup[key] = token
        return token

    def unsubscribe(self, token: int) -> bool:
        self._cleanup()
        if token not in self._records:
            return False
        self._remove_token(token)
        return True

    def emit(self, topic: str, *args, **kwargs) -> dict:
        self._cleanup()
        tokens = sorted(self._topics.get(topic, set()))
        if not tokens:
            return {"delivered": 0, "failed": []}
        delivered = 0
        failed = []
        for token in tokens:
            # Skip if unsubscribed during this emit.
            rec = self._records.get(token)
            if rec is None:
                continue
            cb = self._deref(rec["ref"])
            if cb is None:
                continue
            try:
                cb(*args, **kwargs)
                delivered += 1
            except Exception:  # noqa: BLE001 - isolate callback failures
                failed.append(token)
        return {"delivered": delivered, "failed": failed}

    def subscriber_count(self, topic: str) -> int:
        self._cleanup()
        return len(self._topics.get(topic, set()))

    def live_topics(self) -> list[str]:
        self._cleanup()
        return sorted(self._topics.keys())


def create_weak_event_bus() -> "WeakEventBus":
    return WeakEventBus()
```

## ADV_10（对抗专题）

```python
import copy


def simulate_gc_cycle(root_ids: set[str], nodes: dict[str, dict]) -> dict:
    data = copy.deepcopy(nodes)
    valid_ids = set(data)
    roots = set(r for r in root_ids if r in valid_ids)
    alive = set(valid_ids)
    freed = []
    rescued = []

    # refs: target -> list of source ids (only from alive sources, valid targets)
    def build_refcount():
        rc = {i: 0 for i in alive}
        for r in roots:
            if r in rc:
                rc[r] += 1
        for src in alive:
            for tgt in data[src]["refs"]:
                if tgt in rc:
                    rc[tgt] += 1
        return rc

    # Phase 1: reference-count cascade. Repeatedly free the lexicographically
    # smallest object with zero refcount. No resurrection here.
    while True:
        rc = build_refcount()
        zero = [i for i in alive if rc.get(i, 0) == 0]
        if not zero:
            break
        victim = min(zero)
        alive.discard(victim)
        freed.append({
            "id": victim,
            "phase": "refcount",
            "finalizer": bool(data[victim].get("finalizer", False)),
        })

    # Phase 2: mark-sweep over survivors.
    def reachable_from(root_set):
        seen = set()
        stack = [r for r in root_set if r in alive]
        while stack:
            cur = stack.pop()
            if cur in seen:
                continue
            seen.add(cur)
            for tgt in data[cur]["refs"]:
                if tgt in alive and tgt not in seen:
                    stack.append(tgt)
        return seen

    reachable = reachable_from(roots)
    garbage = alive - reachable

    # Finalizer resurrection: a garbage object with finalizer+resurrect saves
    # itself and everything reachable from it among the garbage.
    saved = set()
    triggers = set()
    if garbage:
        for gid in garbage:
            spec = data[gid]
            if spec.get("finalizer", False) and spec.get("resurrect", False):
                triggers.add(gid)
                # Collect reachable-from-gid restricted to garbage set.
                stack = [gid]
                local = set()
                while stack:
                    cur = stack.pop()
                    if cur in local or cur not in garbage:
                        continue
                    local.add(cur)
                    for tgt in data[cur]["refs"]:
                        if tgt in garbage and tgt not in local:
                            stack.append(tgt)
                saved |= local
        rescued = sorted(saved)
        # roots_after includes only the objects that TRIGGERED resurrection,
        # not those merely rescued as their reachable dependents.
        roots_after = sorted(roots | triggers)
        to_free = sorted(garbage - saved)
        for gid in to_free:
            freed.append({
                "id": gid,
                "phase": "gc",
                "finalizer": bool(data[gid].get("finalizer", False)),
            })
        alive = reachable | saved
    else:
        roots_after = sorted(roots)

    return {
        "alive": sorted(alive),
        "freed": freed,
        "rescued": rescued,
        "roots_after": roots_after,
    }
```

## ALG_01（算法推理）

```python
def schedule_cooling_jobs(jobs: list[tuple[int, int, int, int]]) -> int:
    valid = []
    for s, e, w, t in jobs:
        if s < e:
            valid.append((s, e, w, t))
    if not valid:
        return 0
    valid.sort(key=lambda x: x[0])
    n = len(valid)

    rel = [0] * n
    starts = [0] * n
    for i, (s, e, w, t) in enumerate(valid):
        starts[i] = s
        if t % 2 == 0:
            rel[i] = 2 * e - s
        else:
            r1 = s + 1
            r2 = e - 1
            rel[i] = r1 if r1 > r2 else r2

    coords = sorted(set(rel) | set(starts))
    pos = {v: i + 1 for i, v in enumerate(coords)}
    m = len(coords)
    NEG = float("-inf")
    tree_odd = [NEG] * (m + 1)   # max dp[i][0] (i at odd position) indexed by release time
    tree_even = [NEG] * (m + 1)  # max dp[i][1] (i at even position)

    def update(tree, i, val):
        while i <= m:
            if tree[i] < val:
                tree[i] = val
            i += i & -i

    def query(tree, i):
        res = NEG
        while i > 0:
            if tree[i] > res:
                res = tree[i]
            i -= i & -i
        return res

    best = 0
    for i in range(n):
        s, e, w, t = valid[i]
        q = pos[starts[i]]
        prev_even = query(tree_even, q)  # predecessor at even position
        prev_odd = query(tree_odd, q)    # predecessor at odd position
        dp_odd = w + (prev_even if prev_even > 0 else 0)
        dp_even = (w // 2 if w >= 0 else -w) + prev_odd  # -inf when no predecessor
        if dp_odd > best:
            best = dp_odd
        if dp_even > best:
            best = dp_even
        p = pos[rel[i]]
        update(tree_odd, p, dp_odd)
        if prev_odd != NEG:
            update(tree_even, p, dp_even)
    return best
```

## ALG_02（算法推理）

```python
import heapq


def min_cost_toll_path(n: int, edges: list[tuple[int, int, int]], k: int) -> int:
    if n == 1:
        return 0
    adj = [[] for _ in range(n)]
    for u, v, w in edges:
        if 0 <= u < n and 0 <= v < n:
            adj[u].append((v, w))
    P = k + 1
    INF = float("inf")
    # (phase, last_used_pass) combos: 0=(0,0) 1=(0,1) 2=(1,0) 3=(2,0)
    dist = [INF] * (n * 4 * P)

    start = k  # node 0, combo 0, k passes
    dist[start] = 0
    pq = [(0, start)]
    push = heapq.heappush
    pop = heapq.heappop
    target_base = (n - 1) * 4 * P
    while pq:
        d, s = pop(pq)
        if d > dist[s]:
            continue
        node, r = divmod(s, 4 * P)
        combo, passes = divmod(r, P)
        if node == n - 1 and combo != 3:
            return d
        can_pass = combo != 1 and passes > 0
        for v, w in adj[node]:
            if combo == 2:
                cost = 2 * w
                ns = (v * 4 + 3) * P + passes
            elif combo == 3:
                cost = w // 2
                ns = (v * 4 + 0) * P + passes
            else:
                cost = w
                ns = (v * 4 + 2) * P + passes
            nd = d + cost
            if nd < dist[ns]:
                dist[ns] = nd
                push(pq, (nd, ns))
            if can_pass and w >= 5 and (w & 1):
                ns = (v * 4 + 1) * P + passes - 1
                nd = d + 1
                if nd < dist[ns]:
                    dist[ns] = nd
                    push(pq, (nd, ns))
    best = INF
    for passes in range(P):
        for combo in (0, 1, 2):
            d = dist[target_base + combo * P + passes]
            if d < best:
                best = d
    return -1 if best == INF else best
```

## ALG_03（算法推理）

```python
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
```

## ALG_04（算法推理）

```python
from collections import deque


def min_partition_cost(nums: list[int], min_len: int, max_len: int, k: int) -> int | None:
    n = len(nums)
    if n == 0:
        return 0
    if min_len < 1 or max_len < min_len:
        return None
    INF = 1 << 90
    P = [0] * (n + 1)
    acc = 0
    for i, x in enumerate(nums):
        acc += x
        P[i + 1] = acc
    dp_even = [INF] * (n + 1)  # prefix of length i split into an even number of segments
    dp_odd = [INF] * (n + 1)
    dp_even[0] = 0
    # deques[r][c]: sliding-window minima over j with j % 3 == r of the "j-part" of the
    # cost of a segment with parity c (c == 1: odd-numbered segment, c == 0: even-numbered)
    dq = [[deque(), deque()] for _ in range(3)]
    for i in range(1, n + 1):
        j = i - min_len
        if j >= 0:
            r = j % 3
            if dp_even[j] < INF:
                v = dp_even[j] - P[j] - 2 * nums[j] - j * k
                d = dq[r][1]
                while d and d[-1][1] >= v:
                    d.pop()
                d.append((j, v))
            if dp_odd[j] < INF:
                v = dp_odd[j] + P[j] - j * k
                d = dq[r][0]
                while d and d[-1][1] >= v:
                    d.pop()
                d.append((j, v))
        lim = i - max_len
        ri = i % 3
        best_odd = INF
        best_even = INF
        for r in range(3):
            if r == ri:
                continue
            d = dq[r][1]
            while d and d[0][0] < lim:
                d.popleft()
            if d and d[0][1] < best_odd:
                best_odd = d[0][1]
            d = dq[r][0]
            while d and d[0][0] < lim:
                d.popleft()
            if d and d[0][1] < best_even:
                best_even = d[0][1]
        ik = i * k
        if best_odd < INF:
            dp_odd[i] = P[i] + ik + best_odd
        if best_even < INF:
            dp_even[i] = 2 * nums[i - 1] - P[i] + ik + best_even
    ans = dp_odd[n] if n % 2 == 0 else dp_even[n]
    return None if ans >= INF else ans
```

## ALG_05（算法推理）

```python
def max_cycle_tax_profit(
    n: int,
    edges: list[tuple[int, int, int]],
    node_bonus: list[int],
    start: int,
) -> int | None:
    if n <= 0:
        return None
    adj = [[] for _ in range(n)]
    for u, v, _t in edges:
        adj[u].append(v)

    # ---------- iterative Tarjan SCC (ids are in reverse topological order) ----------
    UNVISITED = -1
    index = [UNVISITED] * n
    low = [0] * n
    on_stack = bytearray(n)
    comp = [-1] * n
    scc_stack = []
    call_stack = []
    counter = 0
    ncomp = 0
    for root in range(n):
        if index[root] != UNVISITED:
            continue
        index[root] = low[root] = counter
        counter += 1
        scc_stack.append(root)
        on_stack[root] = 1
        call_stack.append((root, iter(adj[root])))
        while call_stack:
            v, it = call_stack[-1]
            advanced = False
            for w in it:
                iw = index[w]
                if iw == UNVISITED:
                    index[w] = low[w] = counter
                    counter += 1
                    scc_stack.append(w)
                    on_stack[w] = 1
                    call_stack.append((w, iter(adj[w])))
                    advanced = True
                    break
                elif on_stack[w]:
                    if iw < low[v]:
                        low[v] = iw
            if advanced:
                continue
            call_stack.pop()
            if call_stack:
                pv = call_stack[-1][0]
                if low[v] < low[pv]:
                    low[pv] = low[v]
            if low[v] == index[v]:
                while True:
                    w = scc_stack.pop()
                    on_stack[w] = 0
                    comp[w] = ncomp
                    if w == v:
                        break
                ncomp += 1

    # ---------- per-SCC statistics ----------
    size = [0] * ncomp
    pos_sum = [0] * ncomp
    forced_neg = [0] * ncomp
    for u in range(n):
        c = comp[u]
        size[c] += 1
        b = node_bonus[u]
        if b > 0:
            pos_sum[c] += b
        elif b < 0 and u % 2 == 0:
            forced_neg[c] += b
    min_in_tax = [None] * ncomp
    for u, v, tax in edges:
        if comp[u] == comp[v]:
            c = comp[u]
            if min_in_tax[c] is None or tax < min_in_tax[c]:
                min_in_tax[c] = tax

    is_cycle = [False] * ncomp
    value = [0] * ncomp
    for c in range(ncomp):
        if size[c] >= 2 or min_in_tax[c] is not None:
            is_cycle[c] = True
            net = pos_sum[c] + forced_neg[c]
            t = min_in_tax[c]
            if t % 2 == 1:
                net -= t * size[c]
            else:
                net += t
            value[c] = net
        else:
            is_cycle[c] = False
    for u in range(n):
        c = comp[u]
        if not is_cycle[c]:
            value[c] = node_bonus[u]

    # ---------- cross-SCC edges with effective tax (keep the cheapest per pair) ----------
    cross: dict[int, int] = {}
    for u, v, tax in edges:
        a = comp[u]
        b = comp[v]
        if a == b:
            continue
        if is_cycle[a] and is_cycle[b]:
            if (u % 2) == (v % 2):
                eff = tax
            else:
                eff = 2 * tax
        elif (u % 2) == (v % 2):
            eff = tax // 2
        else:
            eff = tax
        key = a * ncomp + b
        old = cross.get(key)
        if old is None or eff < old:
            cross[key] = eff
    out = [[] for _ in range(ncomp)]
    for key, eff in cross.items():
        a, b = divmod(key, ncomp)
        out[a].append((b, eff))

    # ---------- longest path on the condensation (process ids high -> low) ----------
    NEG = None
    best = [NEG] * ncomp
    s = comp[start]
    best[s] = value[s]
    for c in range(ncomp - 1, -1, -1):
        cur = best[c]
        if cur is None:
            continue
        for b, eff in out[c]:
            cand = cur - eff + value[b]
            if best[b] is None or cand > best[b]:
                best[b] = cand
    ans = None
    for c in range(ncomp):
        if best[c] is not None and not is_cycle[c]:
            if ans is None or best[c] > ans:
                ans = best[c]
    return ans
```

## ALG_06（算法推理）

```python
from bisect import bisect_right


def solve_window_dominance(
    points: list[tuple[int, int, int]],
    queries: list[tuple[int, int, int]],
) -> list[int]:
    groups: dict[tuple[int, int], list[int]] = {}
    for x, y, v in points:
        g = groups.get((x, y))
        if g is None:
            groups[(x, y)] = [1, v]
        else:
            g[0] += 1
            g[1] ^= v
    px: list[int] = []
    py: list[int] = []
    pv: list[int] = []
    for (x, y), (cnt, xr) in groups.items():
        if cnt & 1:
            px.append(x)
            py.append(y)
            pv.append(xr if (x + y) % 2 == 0 else -xr)
    nq = len(queries)
    res = [0] * nq
    if not px:
        return res

    npts = len(px)
    order = sorted(range(npts), key=lambda i: px[i])
    px = [px[i] for i in order]
    py = [py[i] for i in order]
    pv = [pv[i] for i in order]

    ys = sorted(set(py))
    m = len(ys)
    yr = {v: i + 1 for i, v in enumerate(ys)}
    tree = [0] * (m + 1)

    # prefix sums over y (for mode 1: everything with y < qy)
    yorder = sorted(range(npts), key=lambda i: py[i])
    all_y = [py[i] for i in yorder]
    pref = [0] * (npts + 1)
    acc = 0
    for t, i in enumerate(yorder):
        acc += pv[i]
        pref[t + 1] = acc

    qorder = []
    for qi, (qx, qy, mode) in enumerate(queries):
        if mode == 0:
            qorder.append((qx, qy, qi))
        else:
            qorder.append((qx - 1, qy - 1, qi))
    qorder.sort()

    S = [0] * nq
    j = 0
    for X, Y, qi in qorder:
        while j < npts and px[j] <= X:
            i = yr[py[j]]
            v = pv[j]
            while i <= m:
                tree[i] += v
                i += i & -i
            j += 1
        i = bisect_right(ys, Y)
        s = 0
        while i > 0:
            s += tree[i]
            i -= i & -i
        S[qi] = s

    for qi, (qx, qy, mode) in enumerate(queries):
        if mode == 0:
            eo = S[qi]
        else:
            eo = pref[bisect_right(all_y, qy - 1)] - S[qi]
        res[qi] = eo if (qx + qy) % 2 == 0 else -eo
    return res
```

## ALG_07（算法推理）

```python
from collections import deque


def max_token_harvest(text: str, patterns: list[tuple[str, int, int]]) -> int:
    merged: dict[str, list[int]] = {}
    for pat, score, flag in patterns:
        old = merged.get(pat)
        if old is None:
            merged[pat] = [score, flag & 1]
        else:
            old[0] += score
            old[1] ^= flag & 1

    # ---------- trie ----------
    nxt = [[0] * 26]
    fail = [0]
    own0: list = [None]  # (length, score) of the longest-camp-0 pattern ending exactly here
    own1: list = [None]
    for pat, (score, flag) in merged.items():
        cur = 0
        for ch in pat:
            c = ord(ch) - 97
            v = nxt[cur][c]
            if v == 0:
                v = len(nxt)
                nxt.append([0] * 26)
                fail.append(0)
                own0.append(None)
                own1.append(None)
                nxt[cur][c] = v
            cur = v
        if flag == 0:
            own0[cur] = (len(pat), score)
        else:
            own1[cur] = (len(pat), score)

    size = len(nxt)
    best0: list = [None] * size
    best1: list = [None] * size
    root = nxt[0]
    q = deque()
    for c in range(26):
        v = root[c]
        if v:
            q.append(v)
    while q:
        u = q.popleft()
        fu = fail[u]
        o = own0[u]
        best0[u] = o if o is not None else best0[fu]
        o = own1[u]
        best1[u] = o if o is not None else best1[fu]
        row = nxt[u]
        frow = nxt[fu]
        for c in range(26):
            v = row[c]
            if v:
                fail[v] = frow[c]
                q.append(v)
            else:
                row[c] = frow[c]

    # ---------- scan ----------
    n = len(text)
    if n == 0:
        return 0
    cand0: list = [None] * n
    cand1: list = [None] * n
    state = 0
    for r, ch in enumerate(text):
        state = nxt[state][ord(ch) - 97]
        cand0[r] = best0[state]
        cand1[r] = best1[state]

    # ---------- DP ----------
    NEG = float("-inf")
    dp0 = [NEG] * n
    dp1 = [NEG] * n
    pm0 = [NEG] * n    # prefix max of dp0
    pm1s = [NEG] * n   # prefix max of dp1 where previous camp-1 hit has length < 2
    pm1l = [NEG] * n   # prefix max of dp1 where previous camp-1 hit has length >= 2
    m0 = m1s = m1l = NEG
    last = n - 1
    for r in range(n):
        c0 = cand0[r]
        c1 = cand1[r]
        if c0 is not None:
            ln, sc = c0
            b = r - ln
            v = sc
            if b >= 0:
                x = pm0[b]
                if x != NEG:
                    y = x - (sc if sc >= 0 else -sc)
                    if y > v:
                        v = y
                x = pm1s[b]
                y = pm1l[b + 1] if ln >= 2 else pm1l[b]
                if y > x:
                    x = y
                if x != NEG:
                    y = x + 2 * sc
                    if y > v:
                        v = y
            elif ln >= 2:
                x = pm1l[0]
                if x != NEG:
                    y = x + 2 * sc
                    if y > v:
                        v = y
            if r - ln + 1 == 0 or r == last:
                v -= 5
            dp0[r] = v
        if c1 is not None:
            ln, sc = c1
            b = r - ln
            v = sc
            if b >= 0:
                x = pm1s[b]
                y = pm1l[b + 1] if ln >= 2 else pm1l[b]
                if y > x:
                    x = y
                if x != NEG:
                    y = x - (sc if sc >= 0 else -sc)
                    if y > v:
                        v = y
                x = pm0[b]
                if x != NEG:
                    y = x + 2 * sc
                    if y > v:
                        v = y
            elif ln >= 2:
                x = pm1l[0]
                if x != NEG:
                    y = x - (sc if sc >= 0 else -sc)
                    if y > v:
                        v = y
            if r - ln + 1 == 0 or r == last:
                v -= 5
            dp1[r] = v
        x = dp0[r]
        if x > m0:
            m0 = x
        pm0[r] = m0
        x = dp1[r]
        if x != NEG:
            if c1[0] < 2:
                if x > m1s:
                    m1s = x
            elif x > m1l:
                m1l = x
        pm1s[r] = m1s
        pm1l[r] = m1l

    best = 0
    for x in dp0:
        if x > best:
            best = x
    for x in dp1:
        if x > best:
            best = x
    return best
```

## ALG_08（算法推理）

```python
def max_tree_beacon_value(
    n: int,
    edges: list[tuple[int, int]],
    vals: list[int],
    bonus: int,
) -> int:
    NEG = -(1 << 62)
    if n == 1:
        return vals[0] if vals[0] > 0 else 0  # deg 0 is even: red gives +vals[0], blue impossible

    deg = [0] * n
    for u, v in edges:
        deg[u] += 1
        deg[v] += 1
    start = [0] * (n + 1)
    for i in range(n):
        start[i + 1] = start[i] + deg[i]
    fill = start[: n + 1]  # running write cursor per node
    adj = [0] * (2 * (n - 1))
    for u, v in edges:
        adj[fill[u]] = v
        fill[u] += 1
        adj[fill[v]] = u
        fill[v] += 1

    parent = [-1] * n
    order = [0]
    seen = bytearray(n)
    seen[0] = 1
    for u in order:
        for idx in range(start[u], start[u + 1]):
            v = adj[idx]
            if not seen[v]:
                seen[v] = 1
                parent[v] = u
                order.append(v)

    A = [0] * n  # dormant, no red child yet
    B = [NEG] * n  # dormant, exactly one red child
    C = [0] * n  # red
    D = [NEG] * n  # blue with a dormant child
    E = [0] * n  # blue without a dormant child (needs dormant parent)
    for i in range(n):
        x = vals[i]
        C[i] = x if deg[i] % 2 == 0 else -x
        E[i] = 2 * x

    for i in range(n - 1, -1, -1):
        u = order[i]
        fA = A[u]
        fB = B[u]
        fC = C[u]
        fD = D[u]
        fE = E[u]
        pu = parent[u]
        for idx in range(start[u], start[u + 1]):
            v = adj[idx]
            if v == pu:
                continue
            a = A[v]
            b = B[v]
            c = C[v]
            d = D[v]
            e = E[v]
            v0_p0 = a if a >= b else b      # child dormant, parent dormant/blue
            v1_p0 = c                        # child red, parent dormant
            v2_p0 = d if d >= e else e      # child blue, parent dormant (satisfies its need)
            v0_p1 = a                        # child dormant, parent red
            v1_p1 = c + bonus                # child red, parent red
            v2_p2 = d - bonus                # child blue, parent blue (child needs own dormant child)
            t = v0_p0 if v0_p0 >= v2_p0 else v2_p0
            nB = fB + t
            alt = fA + v1_p0
            if alt > nB:
                nB = alt
            nC = fC + (v0_p1 if v0_p1 >= v1_p1 else v1_p1)
            t2 = v0_p0 if v0_p0 >= v2_p2 else v2_p2  # child dormant, parent blue == v0_p0
            nD = fD + t2
            alt = fE + v0_p0
            if alt > nD:
                nD = alt
            fA = fA + t
            fB = nB
            fC = nC
            fD = nD
            fE = fE + v2_p2
        A[u] = fA
        B[u] = fB
        C[u] = fC
        D[u] = fD
        E[u] = fE

    best = A[0]
    if B[0] > best:
        best = B[0]
    if C[0] > best:
        best = C[0]
    if D[0] > best:
        best = D[0]
    return best
```

## ALG_09（算法推理）

```python
def solve_switch_network(
    n: int,
    costs: list[tuple[int, int]],
    constraints: list[tuple],
    comp_penalty: int,
    require_odd_total: bool,
) -> tuple[int, list[int]] | None:
    parent = list(range(n))
    rel = [0] * n  # x[u] ^ x[parent[u]]
    size = [1] * n

    def find(x: int):
        r = 0
        y = x
        while parent[y] != y:
            r ^= rel[y]
            y = parent[y]
        root = y
        rx = r
        y = x
        acc = 0
        while parent[y] != y:
            ny = parent[y]
            old = rel[y]
            parent[y] = root
            rel[y] = rx ^ acc
            acc ^= old
            y = ny
        return root, rx

    for con in constraints:
        kind = con[0]
        if kind == "EQ":
            r = 0
        elif kind == "NEQ":
            r = 1
        elif kind == "PARITY_LOCK":
            r = (con[1] ^ con[2]) & 1
        else:
            continue
        u = con[1]
        v = con[2]
        ru, pu = find(u)
        rv, pv = find(v)
        if ru == rv:
            if (pu ^ pv) != r:
                return None
            continue
        if size[ru] < size[rv]:
            parent[ru] = rv
            rel[ru] = pu ^ r ^ pv
            size[rv] += size[ru]
        else:
            parent[rv] = ru
            rel[rv] = pv ^ r ^ pu
            size[ru] += size[rv]

    fixed: dict[int, int] = {}
    for con in constraints:
        if con[0] == "FIX":
            ru, pu = find(con[1])
            off = con[2] ^ pu
            if ru in fixed:
                if fixed[ru] != off:
                    return None
            else:
                fixed[ru] = off

    roots = [0] * n
    relr = [0] * n  # x[u] ^ x[root]
    for u in range(n):
        r, b = find(u)
        roots[u] = r
        relr[u] = b

    members: dict[int, list[int]] = {}
    for u in range(n):
        members.setdefault(roots[u], []).append(u)

    comp_info = []  # (min_node, options) where options = [(cost, parity, min_node_value)]
    for r, mem in members.items():
        mem.sort()
        c0 = 0
        c1 = 0
        ones0 = 0
        for u in mem:
            b = relr[u]
            cu = costs[u]
            c0 += cu[b]
            c1 += cu[b ^ 1]
            ones0 += b
        sz = len(mem)
        ones1 = sz - ones0
        if sz >= 2:
            if ones0 & 1:
                c0 += comp_penalty
            if ones1 & 1:
                c1 += comp_penalty
        mn = mem[0]
        if r in fixed:
            if fixed[r] == 0:
                opts = [(c0, ones0 & 1, relr[mn])]
            else:
                opts = [(c1, ones1 & 1, relr[mn] ^ 1)]
        else:
            o0 = (c0, ones0 & 1, relr[mn])
            o1 = (c1, ones1 & 1, relr[mn] ^ 1)
            opts = [o0, o1] if relr[mn] == 0 else [o1, o0]
        comp_info.append((mn, r, opts))
    comp_info.sort()

    m = len(comp_info)
    INF = None
    suf = [[INF, INF] for _ in range(m + 1)]
    suf[m][0] = 0
    for i in range(m - 1, -1, -1):
        opts = comp_info[i][2]
        nxt = suf[i + 1]
        cur = suf[i]
        for p in (0, 1):
            best = INF
            for c, par, _mv in opts:
                s = nxt[p ^ par]
                if s is not None:
                    cand = c + s
                    if best is None or cand < best:
                        best = cand
            cur[p] = best

    target = 1 if require_odd_total else 0
    if suf[0][target] is None:
        return None
    assignment = [0] * n
    p = target
    for i in range(m):
        opts = comp_info[i][2]
        want = suf[i][p]
        chosen = None
        for c, par, _mv in opts:
            s = suf[i + 1][p ^ par]
            if s is not None and c + s == want:
                chosen = (c, par, _mv)
                break
        c, par, mv = chosen
        r = comp_info[i][1]
        off = 0 if mv == relr[comp_info[i][0]] else 1
        for u in members[r]:
            assignment[u] = relr[u] ^ off
        p ^= par
    return suf[0][target], assignment
```

## ALG_10（算法推理）

```python
def sum_weird_subarray_scores(nums: list[int]) -> int:
    MOD = 1_000_000_007
    n = len(nums)
    if n < 2:
        return 0
    total = 0
    mx_stack: list[list[int]] = []  # [idx, value, full_contribution]
    mx_sum = 0                        # sum of full contributions of non-top entries
    mn_stack: list[list[int]] = []    # [idx, value, d]
    s1 = [0, 0]                       # per parity of idx: sum of values (non-top entries with odd d)
    s2 = [0, 0]                       # per parity of idx: sum of value * (1 - idx)
    for r in range(n):
        v = nums[r]

        # ---- maximum part (leftmost occurrence representative) ----
        first = True
        while mx_stack and mx_stack[-1][1] < v:
            e = mx_stack.pop()
            if not first:
                mx_sum -= e[2]
            first = False
        if first and mx_stack:
            mx_sum += mx_stack[-1][2]  # previous top becomes a full-range entry
        below = mx_stack[-1][0] if mx_stack else -1
        d = r - below
        tri = d * (d + 1) // 2
        mx_stack.append([r, v, v * tri])
        max_term = mx_sum + v * (tri - 1)

        # ---- minimum part (rightmost occurrence representative) ----
        first = True
        while mn_stack and mn_stack[-1][1] >= v:
            e = mn_stack.pop()
            if not first and e[2] & 1:
                p = e[0] & 1
                s1[p] -= e[1]
                s2[p] -= e[1] * (1 - e[0])
            first = False
        if first and mn_stack:
            e = mn_stack[-1]
            if e[2] & 1:
                p = e[0] & 1
                s1[p] += e[1]
                s2[p] += e[1] * (1 - e[0])
        below = mn_stack[-1][0] if mn_stack else -1
        d = r - below
        mn_stack.append([r, v, d])
        pr = r & 1
        min_term = r * (s1[pr] - s1[pr ^ 1]) + (s2[pr] - s2[pr ^ 1])
        if d % 2 == 0:
            min_term -= v  # top entry with even d: l in (below, r-1] majority parity != parity(r)

        total += (2 if r & 1 else -1) * (max_term + min_term)
    return total % MOD
```

## BUG_01（缺陷修复）

```python
from decimal import Decimal, ROUND_HALF_UP


_ONE = Decimal("1")
_HUNDRED = Decimal("100")


def _to_cents(rate_raw, amount) -> int:
    val = Decimal(str(amount))
    rate = Decimal(str(rate_raw))
    return int((val * rate * _HUNDRED).quantize(_ONE, rounding=ROUND_HALF_UP))


def _round_half_up_div(numerator: int, denominator: int) -> int:
    if denominator == 0:
        return 0
    if numerator >= 0:
        return (numerator * 2 + denominator) // (denominator * 2)
    return -((-numerator * 2 + denominator) // (denominator * 2))


def _hamilton_split(total: int, splits: list[tuple[str, int]]) -> list[tuple[str, int]]:
    """Largest-remainder allocation of integer `total` by weights in basis points."""
    allocated: list[tuple[str, int]] = []
    remainders = []
    used = 0
    for idx, (acc, bps) in enumerate(splits):
        exact = total * int(bps)
        base = exact // 10000
        used += base
        allocated.append((acc, base))
        remainders.append((-(exact % 10000), idx))
    leftover = total - used
    if leftover > 0:
        remainders.sort()
        for _, idx in remainders[:leftover]:
            acc, base = allocated[idx]
            allocated[idx] = (acc, base + 1)
    return allocated


class _LegacyBatchContext:
    def __init__(self, config: dict):
        self.rates = dict(config.get("rates", {}))
        self.fee_tiers = sorted(config.get("fee_tiers", [(0, 0)]), key=lambda x: x[0])
        self.platform_account = config.get("platform_account", "_platform")
        self.accounts: dict[str, int] = {}
        self.charges: dict[str, dict] = {}
        self.orders: dict[str, dict] = {}
        self.seen_events: set[str] = set()
        self.total_gross = 0
        self.total_refunded = 0
        self.platform_fee = 0

    def _credit(self, account: str, delta: int) -> None:
        self.accounts[account] = self.accounts.get(account, 0) + delta

    def _pick_tier_bps(self, gross_cents: int) -> int:
        chosen = self.fee_tiers[0][1] if self.fee_tiers else 0
        for threshold, bps in self.fee_tiers:
            if gross_cents >= threshold:
                chosen = bps
            else:
                break
        return chosen

    def _convert_to_cents(self, currency: str, amount) -> int:
        rate_raw = self.rates.get(currency, "1.0")
        return _to_cents(rate_raw, amount)

    def _split_amount(self, net_cents: int, splits: list[tuple[str, int]]) -> list[tuple[str, int]]:
        return _hamilton_split(net_cents, splits)

    def _ensure_order(self, order_id: str) -> dict:
        if order_id not in self.orders:
            self.orders[order_id] = {
                "gross": 0,
                "refunded": 0,
                "fee_charged": 0,
                "fee_refunded": 0,
            }
        return self.orders[order_id]

    def _handle_charge(self, ev: dict) -> None:
        eid = ev["event_id"]
        oid = ev["order_id"]
        splits = ev.get("splits") or []
        if not splits:
            return
        gross = self._convert_to_cents(ev["currency"], ev["amount"])
        if gross <= 0:
            return
        bps = self._pick_tier_bps(gross)
        fee = (gross * bps + 5000) // 10000
        net = gross - fee
        parts = self._split_amount(net, splits)
        for acc, part in parts:
            self._credit(acc, part)
        self._credit(self.platform_account, fee)
        self.platform_fee += fee
        self.total_gross += gross
        st = self._ensure_order(oid)
        st["gross"] += gross
        st["fee_charged"] += fee
        allocated: dict[str, int] = {}
        for acc, part in parts:
            allocated[acc] = allocated.get(acc, 0) + part
        self.charges[eid] = {
            "order_id": oid,
            "currency": ev["currency"],
            "gross": gross,
            "remaining_gross": gross,
            "fee": fee,
            "remaining_fee": fee,
            "net": net,
            "splits": list(splits),
            "allocated": allocated,
        }

    def _handle_refund(self, ev: dict) -> None:
        parent_id = ev.get("parent_id", "")
        charge = self.charges.get(parent_id)
        if charge is None:
            return
        req_gross = self._convert_to_cents(ev["currency"], ev["amount"])
        if req_gross <= 0 or charge["remaining_gross"] <= 0:
            return
        eff_gross = min(req_gross, charge["remaining_gross"])
        remaining_gross_after = charge["remaining_gross"] - eff_gross
        if remaining_gross_after == 0:
            # fully refunded: give back every remaining fee cent
            ref_fee = charge["remaining_fee"]
        else:
            # pro-rata on the ORIGINAL fee ratio of the charge, rounded half up
            ref_fee = _round_half_up_div(eff_gross * charge["fee"], charge["gross"])
        if ref_fee > charge["remaining_fee"]:
            ref_fee = charge["remaining_fee"]
        if ref_fee < 0:
            ref_fee = 0
        ref_net = eff_gross - ref_fee
        parts = self._split_amount(ref_net, charge["splits"])
        for acc, part in parts:
            self._credit(acc, -part)
        self._credit(self.platform_account, -ref_fee)
        charge["remaining_gross"] = remaining_gross_after
        charge["remaining_fee"] -= ref_fee
        self.platform_fee -= ref_fee
        self.total_refunded += eff_gross
        st = self._ensure_order(charge["order_id"])
        st["refunded"] += eff_gross
        st["fee_refunded"] += ref_fee

    def _handle_adjust(self, ev: dict) -> None:
        acc = ev.get("account")
        if not acc:
            return
        delta = self._convert_to_cents(ev.get("currency", "CNY"), ev["amount"])
        self._credit(acc, delta)

    def _validate_event_shape(self, ev: dict) -> bool:
        if not isinstance(ev, dict):
            return False
        eid = ev.get("event_id")
        etype = ev.get("type")
        if not eid or etype not in ("CHARGE", "REFUND", "ADJUST"):
            return False
        if etype in ("CHARGE", "REFUND") and not ev.get("order_id"):
            return False
        if "amount" not in ev:
            return False
        return True

    def _validate_splits(self, splits: list[tuple[str, int]]) -> bool:
        if not splits:
            return False
        total_bps = 0
        for item in splits:
            if len(item) != 2 or not item[0]:
                return False
            total_bps += int(item[1])
        return total_bps == 10000

    def _record_audit_entry(self, eid: str, etype: str, order_id: str, gross: int, fee: int) -> None:
        if not hasattr(self, "_audit_log"):
            self._audit_log = []
        self._audit_log.append((eid, etype, order_id, gross, fee))

    def process(self, events: list[dict]) -> None:
        for ev in events:
            if not self._validate_event_shape(ev):
                continue
            eid = ev["event_id"]
            if eid in self.seen_events:
                continue
            self.seen_events.add(eid)
            etype = ev.get("type")
            if etype == "CHARGE":
                if self._validate_splits(ev.get("splits") or []):
                    self._handle_charge(ev)
                    self._record_audit_entry(eid, etype, ev["order_id"], self.total_gross, self.platform_fee)
            elif etype == "REFUND":
                self._handle_refund(ev)
                self._record_audit_entry(eid, etype, ev.get("order_id", ""), self.total_refunded, self.platform_fee)
            elif etype == "ADJUST":
                self._handle_adjust(ev)
                self._record_audit_entry(eid, etype, ev.get("order_id", ""), 0, self.platform_fee)

    def build_report(self) -> dict:
        clean_accounts = {
            k: int(v)
            for k, v in self.accounts.items()
            if k != self.platform_account
        }
        clean_orders = {}
        for oid, st in self.orders.items():
            clean_orders[oid] = {
                "gross": int(st["gross"]),
                "refunded": int(st["refunded"]),
                "fee_charged": int(st["fee_charged"]),
                "fee_refunded": int(st["fee_refunded"]),
            }
        return {
            "accounts": clean_accounts,
            "platform_fee": int(self.platform_fee),
            "total_gross": int(self.total_gross),
            "total_refunded": int(self.total_refunded),
            "order_states": clean_orders,
        }


def settle_billing_ledger(events: list[dict], config: dict) -> dict:
    ctx = _LegacyBatchContext(config)
    ctx.process(events)
    return ctx.build_report()
```

## BUG_02（缺陷修复）

```python
import copy


class _InventoryEngine:
    def __init__(self, initial_batches: list[dict]):
        self.batches: dict[tuple[str, str], dict] = {}
        self.reservations: dict[str, dict] = {}
        self.shortages: list[dict] = []
        self.total_shipped = 0
        for b in initial_batches:
            key = (b["warehouse"], b["batch_id"])
            copied = dict(b)
            copied.setdefault("reserved", 0)
            # deep-copy isolation of nested attrs (lists / nested dicts)
            copied["attrs"] = copy.deepcopy(b.get("attrs", {}))
            self.batches[key] = copied

    def _available(self, rec: dict) -> int:
        return rec["qty"] - rec["reserved"]

    def _collect_candidates(self, warehouse: str, sku: str) -> list[tuple[tuple[str, str], dict]]:
        matched = []
        for key, rec in self.batches.items():
            if rec["warehouse"] == warehouse and rec["sku"] == sku:
                attrs = rec.get("attrs", {})
                if not attrs.get("quarantine", False):
                    matched.append((key, rec))
        matched.sort(key=lambda item: (item[1]["expiry"], item[0][1]))
        return matched

    def _handle_inbound(self, op: dict) -> None:
        wh = op["warehouse"]
        bid = op["batch_id"]
        key = (wh, bid)
        qty = int(op.get("qty", 0))
        if qty <= 0:
            return
        if key in self.batches:
            self.batches[key]["qty"] += qty
            return
        self.batches[key] = {
            "batch_id": bid,
            "warehouse": wh,
            "sku": op["sku"],
            "expiry": op["expiry"],
            "qty": qty,
            "reserved": 0,
            "attrs": copy.deepcopy(op.get("attrs", {})),
        }

    def _handle_reserve(self, op: dict) -> None:
        req_id = op["req_id"]
        wh = op["warehouse"]
        sku = op["sku"]
        need = int(op.get("qty", 0))
        if need <= 0 or req_id in self.reservations:
            return
        candidates = self._collect_candidates(wh, sku)
        rem = need
        allocs: dict[str, int] = {}
        for (_, bid), rec in candidates:
            avail = self._available(rec)
            if avail <= 0:
                continue  # ghost batch: keep looking at later-expiry batches
            take = avail if avail < rem else rem
            rec["reserved"] += take
            allocs[bid] = allocs.get(bid, 0) + take
            rem -= take
            if rem == 0:
                break
        allocated = need - rem
        status = "RESERVED" if rem == 0 else ("PARTIAL" if allocated > 0 else "FAILED")
        self.reservations[req_id] = {
            "warehouse": wh,
            "sku": sku,
            "status": status,
            "requested": need,
            "allocated": allocated,
            "allocations": allocs,
        }
        if rem > 0:
            self.shortages.append({
                "req_id": req_id,
                "warehouse": wh,
                "sku": sku,
                "shortage": rem,
            })

    def _handle_release(self, op: dict) -> None:
        req_id = op["req_id"]
        res = self.reservations.get(req_id)
        if res is None or res["status"] in ("SHIPPED", "RELEASED"):
            return
        wh = res["warehouse"]
        for bid, cnt in res["allocations"].items():
            rec = self.batches.get((wh, bid))
            if rec is not None:
                rec["reserved"] = max(0, rec["reserved"] - cnt)
        res["status"] = "RELEASED"

    def _handle_ship(self, op: dict) -> None:
        req_id = op.get("req_id")
        if req_id and req_id in self.reservations:
            res = self.reservations[req_id]
            if res["status"] in ("SHIPPED", "RELEASED"):
                return
            wh = res["warehouse"]
            shipped_here = 0
            for bid, cnt in res["allocations"].items():
                rec = self.batches.get((wh, bid))
                if rec is not None:
                    actual = min(cnt, rec["qty"], rec["reserved"])
                    rec["qty"] -= actual
                    rec["reserved"] = max(0, rec["reserved"] - actual)
                    shipped_here += actual
            res["status"] = "SHIPPED"
            self.total_shipped += shipped_here
            return
        if op.get("immediate", False):
            wh = op["warehouse"]
            sku = op["sku"]
            need = int(op.get("qty", 0))
            if need <= 0:
                return
            rem = need
            for (_, _), rec in self._collect_candidates(wh, sku):
                avail = self._available(rec)
                if avail <= 0:
                    continue  # ghost batch: keep looking
                take = avail if avail < rem else rem
                rec["qty"] -= take
                rem -= take
                self.total_shipped += take
                if rem == 0:
                    break

    def _handle_transfer(self, op: dict) -> None:
        from_wh = op["from_warehouse"]
        to_wh = op["to_warehouse"]
        src_bid = op["batch_id"]
        dst_bid = op.get("new_batch_id", src_bid)
        if "transfer_qty" in op:
            tqty = int(op.get("transfer_qty", 0))
        else:
            tqty = int(op.get("qty", 0))
        src_key = (from_wh, src_bid)
        src = self.batches.get(src_key)
        if src is None or tqty <= 0:
            return
        avail = self._available(src)
        if avail <= 0:
            return
        move_qty = min(avail, tqty)
        src["qty"] -= move_qty
        dst_key = (to_wh, dst_bid)
        if dst_key in self.batches and dst_key != src_key:
            dst = self.batches[dst_key]
            dst["qty"] += move_qty
        else:
            dst = {
                "batch_id": dst_bid,
                "warehouse": to_wh,
                "sku": src["sku"],
                "expiry": src["expiry"],
                "qty": move_qty,
                "reserved": 0,
                "attrs": copy.deepcopy(src["attrs"]),  # isolated copy
            }
            self.batches[dst_key] = dst
        updates = op.get("attr_updates")
        if updates:
            dst["attrs"].update(copy.deepcopy(updates))
        add_tags = op.get("add_tags")
        if add_tags:
            tags = dst["attrs"].setdefault("tags", [])
            tags.extend(add_tags)

    def run(self, operations: list[dict]) -> dict:
        for op in operations:
            kind = op.get("op")
            if kind == "INBOUND":
                self._handle_inbound(op)
            elif kind == "RESERVE":
                self._handle_reserve(op)
            elif kind == "RELEASE":
                self._handle_release(op)
            elif kind == "SHIP":
                self._handle_ship(op)
            elif kind == "TRANSFER":
                self._handle_transfer(op)
        clean_batches = {}
        for key, rec in self.batches.items():
            clean_batches[key] = {
                "warehouse": rec["warehouse"],
                "sku": rec["sku"],
                "expiry": rec["expiry"],
                "qty": rec["qty"],
                "reserved": rec["reserved"],
                "attrs": rec["attrs"],
            }
        clean_res = {}
        for rid, res in self.reservations.items():
            clean_res[rid] = {
                "status": res["status"],
                "requested": res["requested"],
                "allocated": res["allocated"],
                "allocations": dict(res["allocations"]),
            }
        return {
            "batches": clean_batches,
            "reservations": clean_res,
            "shortages": list(self.shortages),
            "total_shipped": self.total_shipped,
        }


def reconcile_inventory_batches(
    initial_batches: list[dict],
    operations: list[dict],
) -> dict:
    engine = _InventoryEngine(initial_batches)
    return engine.run(operations)
```

## BUG_03（缺陷修复）

```python
import hashlib


class _RuleMatcher:
    def __init__(self):
        self._compiled_ops = {
            "eq": self._op_eq,
            "neq": self._op_neq,
            "in": self._op_in,
            "gte": self._op_gte,
            "lte": self._op_lte,
            "contains": self._op_contains,
        }

    @staticmethod
    def _op_eq(left, right) -> bool:
        return left == right

    @staticmethod
    def _op_neq(left, right) -> bool:
        return left != right

    @staticmethod
    def _op_in(left, right) -> bool:
        if right is None:
            return False
        try:
            return left in right
        except TypeError:
            return False

    @staticmethod
    def _op_gte(left, right) -> bool:
        if left is None or right is None:
            return False
        try:
            return left >= right
        except TypeError:
            return False

    @staticmethod
    def _op_lte(left, right) -> bool:
        if left is None or right is None:
            return False
        try:
            return left <= right
        except TypeError:
            return False

    @staticmethod
    def _op_contains(left, right) -> bool:
        if left is None or right is None:
            return False
        try:
            return right in left
        except TypeError:
            return False

    def match_all(self, conditions: list, attrs: dict) -> bool:
        for cond in conditions:
            if len(cond) != 3:
                return False
            field, op, target = cond
            fn = self._compiled_ops.get(op)
            if fn is None:
                return False
            if field not in attrs:
                return False
            if not fn(attrs[field], target):
                return False
        return True


def _bucket_score(flag_name: str, user_id: str) -> int:
    digest = hashlib.sha256(f"{flag_name}:{user_id}".encode("utf-8")).digest()
    raw = int.from_bytes(digest[:4], "big")
    return raw % 10000


def _resolve_single_flag(flag_name: str, spec: dict, req: dict, matcher: _RuleMatcher):
    """Resolve one flag for one request with strict falsey handling.

    No cross-request state: everything is derived from this request's data only.
    Precedence: req_override > user_override > rule > default.
    A key is "configured" when it is explicitly present and its value is not None.
    False / 0 / "" are valid configured values and must not be swallowed.
    """
    user_id = req["user_id"]
    env = req["env"]
    attrs = req["attrs"]
    req_ov = req["req_overrides"]

    # 1. request-level override (highest)
    if flag_name in req_ov and req_ov[flag_name] is not None:
        return req_ov[flag_name], "req_override"

    # 2. user-level override
    user_ov = spec["user_overrides"]
    if user_id in user_ov and user_ov[user_id] is not None:
        return user_ov[user_id], "user_override"

    # 3. rollout rules (first match wins); use an explicit hit flag so that
    #    a matched rule with a falsey value still counts as "rule".
    for rule in spec["rollout"]:
        rule_env = rule["env"]
        if rule_env is not None and rule_env != env:
            continue
        if not matcher.match_all(rule["conditions"], attrs):
            continue
        pct = rule["percent"]
        if pct < 10000 and _bucket_score(flag_name, user_id) >= pct:
            continue
        return rule["value"], "rule"

    # 4. default fallback
    return spec["default"], "default"


class _FlagEvaluator:
    def __init__(self, flags_spec: dict[str, dict]):
        self.flags_spec = flags_spec
        self.matcher = _RuleMatcher()

    def _compile_flag_index(self) -> dict[str, dict]:
        indexed: dict[str, dict] = {}
        for name, spec in self.flags_spec.items():
            rules = []
            for r in spec.get("rollout", []):
                rules.append({
                    "env": r.get("env"),
                    "conditions": list(r.get("conditions") or []),
                    "percent": int(r.get("percent", 10000)),
                    "value": r.get("value"),
                })
            indexed[name] = {
                "default": spec.get("default"),
                "user_overrides": dict(spec.get("user_overrides") or {}),
                "rollout": rules,
            }
        return indexed

    def _sanitize_request(self, req: dict) -> dict:
        raw_attrs = req.get("attrs") or {}
        clean_attrs = {}
        for k, v in raw_attrs.items():
            clean_attrs[str(k)] = v
        raw_ov = req.get("req_overrides") or {}
        clean_ov = {}
        for k, v in raw_ov.items():
            clean_ov[str(k)] = v
        return {
            "user_id": str(req.get("user_id", "")),
            "env": str(req.get("env", "prod")),
            "attrs": clean_attrs,
            "req_overrides": clean_ov,
        }

    def eval_one(self, raw_req: dict) -> dict:
        req = self._sanitize_request(raw_req)
        values = {}
        sources = {}
        for flag_name, spec in self._compiled_index.items():
            val, src = _resolve_single_flag(flag_name, spec, req, self.matcher)
            values[flag_name] = val
            sources[flag_name] = src
        return {
            "user_id": req["user_id"],
            "env": req["env"],
            "values": values,
            "sources": sources,
        }

    def eval_batch(self, requests: list[dict]) -> list[dict]:
        out = []
        source_hits: dict[str, int] = {}
        for raw_req in requests:
            res = self.eval_one(raw_req)
            for src in res["sources"].values():
                source_hits[src] = source_hits.get(src, 0) + 1
            out.append(res)
        self._last_summary = source_hits
        return out


def evaluate_feature_flags(
    flags_spec: dict[str, dict],
    requests: list[dict],
) -> list[dict]:
    evaluator = _FlagEvaluator(flags_spec)
    evaluator._compiled_index = evaluator._compile_flag_index()
    return evaluator.eval_batch(requests)
```

## BUG_04（缺陷修复）

```python
class _TimeseriesCleaner:
    def __init__(self, origin_ms: int, bucket_ms: int, outlier_delta: float, max_gap_buckets: int):
        if bucket_ms <= 0:
            raise ValueError("bucket_ms must be positive")
        self.origin_ms = origin_ms
        self.bucket_ms = bucket_ms
        self.outlier_delta = outlier_delta
        self.max_gap_buckets = max(0, max_gap_buckets)

    def _dedup_sorted(self, readings: list[tuple[int, float]]) -> list[tuple[int, float]]:
        ordered = sorted(readings, key=lambda x: x[0])
        if not ordered:
            return []
        merged: list[tuple[int, float]] = []
        cur_ts = ordered[0][0]
        acc = 0.0
        cnt = 0
        for ts, val in ordered:
            if ts == cur_ts:
                acc += float(val)
                cnt += 1
            else:
                merged.append((cur_ts, acc / cnt))
                cur_ts = ts
                acc = float(val)
                cnt = 1
        merged.append((cur_ts, acc / cnt))
        return merged

    def _filter_outliers(self, points: list[tuple[int, float]]) -> list[tuple[int, float]]:
        # Single-pass filter into a NEW list. Removing in place while advancing
        # the index skipped the second of two consecutive outliers; here every
        # point is examined exactly once and a rejected point never advances
        # last_valid, so a spike chain is fully removed.
        kept: list[tuple[int, float]] = []
        if not points:
            return kept
        last_valid = points[0][1]
        kept.append(points[0])
        for ts, val in points[1:]:
            if abs(val - last_valid) > self.outlier_delta:
                continue
            kept.append((ts, val))
            last_valid = val
        return kept

    def _bucketize(self, points: list[tuple[int, float]]) -> dict[int, tuple[float, int]]:
        groups: dict[int, list[float]] = {}
        for ts, val in points:
            # True floor division: correct for ts < origin_ms (negative buckets).
            b_idx = (ts - self.origin_ms) // self.bucket_ms
            groups.setdefault(b_idx, [0.0, 0])
            groups[b_idx][0] += val
            groups[b_idx][1] += 1
        return {b: (t / c, c) for b, (t, c) in groups.items()}

    def _build_gap_entries(self, left_idx: int, left_val: float, right_idx: int, right_val: float) -> list[dict]:
        gap = right_idx - left_idx - 1
        entries: list[dict] = []
        if gap <= 0:
            return entries
        step = (right_val - left_val) / (gap + 1)
        for k in range(1, gap + 1):
            b_idx = left_idx + k
            start_ts = self.origin_ms + b_idx * self.bucket_ms
            if gap <= self.max_gap_buckets:
                val = round(left_val + step * k, 4)
                entries.append({
                    "bucket_idx": b_idx,
                    "bucket_start": start_ts,
                    "value": val,
                    "count": 0,
                    "interpolated": True,
                })
            else:
                entries.append({
                    "bucket_idx": b_idx,
                    "bucket_start": start_ts,
                    "value": None,
                    "count": 0,
                    "interpolated": False,
                })
        return entries

    def _normalize_inputs(self, readings: list[tuple[int, float]]) -> list[tuple[int, float]]:
        sanitized: list[tuple[int, float]] = []
        for item in readings:
            if len(item) != 2:
                continue
            ts = int(item[0])
            val = float(item[1])
            if val != val:
                continue
            sanitized.append((ts, val))
        return sanitized

    def _compute_quality_stats(self, timeline: list[dict]) -> dict:
        raw_count = 0
        interp_count = 0
        missing_count = 0
        min_val = None
        max_val = None
        for row in timeline:
            v = row["value"]
            if v is None:
                missing_count += 1
            else:
                if min_val is None or v < min_val:
                    min_val = v
                if max_val is None or v > max_val:
                    max_val = v
                if row["interpolated"]:
                    interp_count += 1
                else:
                    raw_count += 1
        return {
            "raw_buckets": raw_count,
            "interpolated_buckets": interp_count,
            "missing_buckets": missing_count,
            "min_val": min_val,
            "max_val": max_val,
        }

    def _assemble_timeline(self, buckets: dict[int, tuple[float, int]]) -> list[dict]:
        keys = sorted(buckets.keys())
        timeline: list[dict] = []
        prev_idx = None
        prev_val = None
        for b_idx in keys:
            mean_val, cnt = buckets[b_idx]
            if prev_idx is not None and b_idx - prev_idx > 1:
                timeline.extend(self._build_gap_entries(prev_idx, prev_val, b_idx, mean_val))
            timeline.append({
                "bucket_idx": b_idx,
                "bucket_start": self.origin_ms + b_idx * self.bucket_ms,
                "value": round(mean_val, 4),
                "count": cnt,
                "interpolated": False,
            })
            prev_idx = b_idx
            prev_val = mean_val
        return timeline


def merge_sensor_timeseries(
    readings: list[tuple[int, float]],
    origin_ms: int,
    bucket_ms: int,
    outlier_delta: float,
    max_gap_buckets: int,
) -> list[dict]:
    cleaner = _TimeseriesCleaner(origin_ms, bucket_ms, outlier_delta, max_gap_buckets)
    clean = cleaner._normalize_inputs(readings)
    if not clean:
        return []
    deduped = cleaner._dedup_sorted(clean)
    filtered = cleaner._filter_outliers(deduped)
    if not filtered:
        return []
    buckets = cleaner._bucketize(filtered)
    return cleaner._assemble_timeline(buckets)
```

## BUG_05（缺陷修复）

```python
from collections import deque
import heapq


class _OrderBookEngine:
    def __init__(self):
        self.buy_prices: list[int] = []
        self.sell_prices: list[int] = []
        self.buy_levels: dict[int, deque] = {}
        self.sell_levels: dict[int, deque] = {}
        self.buy_qty: dict[int, int] = {}
        self.sell_qty: dict[int, int] = {}
        self.orders: dict[str, dict] = {}
        self.trades: list[dict] = []
        self.cancelled: list[str] = []

    def _level_map(self, side: str) -> tuple[dict[int, deque], dict[int, int], list[int]]:
        if side == "BUY":
            return self.buy_levels, self.buy_qty, self.buy_prices
        return self.sell_levels, self.sell_qty, self.sell_prices

    def _push_price(self, side: str, price: int) -> None:
        if side == "BUY":
            heapq.heappush(self.buy_prices, -price)
        else:
            heapq.heappush(self.sell_prices, price)

    def _best_opp_price(self, incoming_side: str) -> int | None:
        if incoming_side == "BUY":
            while self.sell_prices:
                p = self.sell_prices[0]
                q = self.sell_levels.get(p)
                if q and self.sell_qty.get(p, 0) > 0:
                    return p
                heapq.heappop(self.sell_prices)
            return None
        while self.buy_prices:
            p = -self.buy_prices[0]
            q = self.buy_levels.get(p)
            if q and self.buy_qty.get(p, 0) > 0:
                return p
            heapq.heappop(self.buy_prices)
        return None

    def _price_crosses(self, incoming_side: str, my_price: int, opp_price: int) -> bool:
        if incoming_side == "BUY":
            return my_price >= opp_price
        return my_price <= opp_price

    def _cancel_resting(self, order: dict, deduct_depth: bool = True) -> None:
        if not order["active"]:
            return
        order["active"] = False
        side = order["side"]
        price = order["price"]
        levels, qty_map, _ = self._level_map(side)
        if deduct_depth:
            qty_map[price] = max(0, qty_map.get(price, 0) - order["visible"])
        order["visible"] = 0
        order["hidden"] = 0
        self.cancelled.append(order["order_id"])
        q = levels.get(price)
        if q is not None:
            while q and not q[0]["active"]:
                q.popleft()
            if not q:
                levels.pop(price, None)
                qty_map.pop(price, None)

    def _add_resting(self, order_id: str, trader: str, side: str, price: int, rem_qty: int, peak: int | None) -> None:
        if rem_qty <= 0:
            return
        if peak is None or peak <= 0:
            visible = rem_qty
            hidden = 0
            eff_peak = 0
        else:
            visible = min(rem_qty, peak)
            hidden = rem_qty - visible
            eff_peak = peak
        order = {
            "order_id": order_id,
            "trader": trader,
            "side": side,
            "price": price,
            "visible": visible,
            "hidden": hidden,
            "peak": eff_peak,
            "active": True,
        }
        self.orders[order_id] = order
        levels, qty_map, _ = self._level_map(side)
        if price not in levels:
            levels[price] = deque()
            qty_map[price] = 0
            self._push_price(side, price)
        levels[price].append(order)
        qty_map[price] += visible

    def _record_trade(self, incoming_id: str, incoming_side: str, resting: dict, trade_qty: int) -> None:
        if incoming_side == "BUY":
            buy_id, sell_id = incoming_id, resting["order_id"]
        else:
            buy_id, sell_id = resting["order_id"], incoming_id
        self.trades.append({
            "buy_id": buy_id,
            "sell_id": sell_id,
            "price": resting["price"],
            "qty": trade_qty,
        })

    def _match_incoming(self, order_id: str, trader: str, side: str, price: int, qty: int, peak: int | None) -> None:
        opp_side = "SELL" if side == "BUY" else "BUY"
        opp_levels, opp_qty_map, _ = self._level_map(opp_side)
        rem = qty
        while rem > 0:
            best_p = self._best_opp_price(side)
            if best_p is None or not self._price_crosses(side, price, best_p):
                break
            q = opp_levels[best_p]
            while q and rem > 0:
                head = q[0]
                if not head["active"]:
                    q.popleft()
                    continue
                if head["trader"] == trader:
                    # STP: cancel the whole resting order (including hidden),
                    # deduct its remaining visible depth and remove the level
                    # if empty. _cancel_resting pops the inactive queue head.
                    self._cancel_resting(head, deduct_depth=True)
                    continue
                take = head["visible"] if head["visible"] < rem else rem
                head["visible"] -= take
                opp_qty_map[best_p] -= take
                rem -= take
                self._record_trade(order_id, side, head, take)
                if head["visible"] == 0:
                    if head["hidden"] > 0:
                        replenish = min(head["hidden"], head["peak"])
                        head["hidden"] -= replenish
                        head["visible"] = replenish
                        opp_qty_map[best_p] += replenish
                        # Defect 1 fix: once a visible slice is fully consumed,
                        # the iceberg must leave the head and re-join the TAIL
                        # of the same price level (FIFO), letting later orders
                        # at this price trade first.
                        q.popleft()
                        q.append(head)
                    else:
                        head["active"] = False
                        q.popleft()
            if not q:
                opp_levels.pop(best_p, None)
                opp_qty_map.pop(best_p, None)
        if rem > 0:
            self._add_resting(order_id, trader, side, price, rem, peak)

    def process(self, events: list[dict]) -> dict:
        for ev in events:
            etype = ev.get("type")
            if etype == "CANCEL":
                oid = ev.get("order_id", "")
                ord_obj = self.orders.get(oid)
                if ord_obj and ord_obj["active"]:
                    self._cancel_resting(ord_obj, deduct_depth=True)
            elif etype in ("LIMIT", "ICEBERG"):
                oid = ev["order_id"]
                if oid in self.orders:
                    continue
                qty = int(ev.get("qty", 0))
                if qty <= 0:
                    continue
                peak = int(ev["peak"]) if etype == "ICEBERG" else None
                self._match_incoming(oid, ev["trader"], ev["side"], int(ev["price"]), qty, peak)

        buys = sorted(
            ((p, q) for p, q in self.buy_qty.items() if q > 0),
            key=lambda x: -x[0],
        )
        sells = sorted(
            ((p, q) for p, q in self.sell_qty.items() if q > 0),
            key=lambda x: x[0],
        )
        resting = {
            oid: {
                "side": o["side"],
                "price": o["price"],
                "visible": o["visible"],
                "hidden": o["hidden"],
            }
            for oid, o in self.orders.items()
            if o["active"]
        }
        return {
            "trades": self.trades,
            "book": {"BUY": buys, "SELL": sells},
            "cancelled": self.cancelled,
            "resting": resting,
        }


def route_order_matching(events: list[dict]) -> dict:
    return _OrderBookEngine().process(events)
```

## BUG_06（缺陷修复）

```python
def _clean_path_token(raw_path):
    if not raw_path:
        return "/"
    parts = []
    for seg in str(raw_path).split("/"):
        if seg:
            parts.append(seg)
    if not parts:
        return "/"
    return "/" + "/".join(parts)


def _split_action_tokens(raw_actions):
    out = []
    if not isinstance(raw_actions, (list, tuple)):
        return out
    for item in raw_actions:
        s = str(item).strip().upper()
        if s and s not in out:
            out.append(s)
    return out


class _PolicyCompileContext:
    def __init__(self, role_defs, binding_rows):
        self.role_map = {}
        self.binding_index = {}
        self.inherit_cache = {}
        self.audit_hits = 0
        self._ingest_roles(role_defs)
        self._ingest_bindings(binding_rows)

    def _ingest_roles(self, role_defs):
        for r in role_defs:
            rname = str(r.get("name", "")).strip()
            if not rname:
                continue
            parents = []
            for p in r.get("parents", []) or []:
                pname = str(p).strip()
                if pname and pname not in parents:
                    parents.append(pname)
            norm_rules = []
            for rule in r.get("rules", []) or []:
                eff = str(rule.get("effect", "DENY")).strip().upper()
                if eff not in ("ALLOW", "DENY"):
                    eff = "DENY"
                rpath = _clean_path_token(rule.get("path", "/"))
                is_wildcard = False
                base_prefix = rpath
                if rpath == "/*":
                    is_wildcard = True
                    base_prefix = "/"
                elif rpath.endswith("/*"):
                    is_wildcard = True
                    base_prefix = rpath[:-2] or "/"
                prio_raw = rule.get("priority", 0)
                try:
                    prio = int(prio_raw)
                except (TypeError, ValueError):
                    prio = 0
                acts = _split_action_tokens(rule.get("actions", []))
                norm_rules.append({
                    "effect": eff,
                    "raw_path": rpath,
                    "prefix": base_prefix,
                    "wildcard": is_wildcard,
                    "priority": prio,
                    "actions": acts,
                    "role": rname,
                })
            self.role_map[rname] = {
                "name": rname,
                "parents": parents,
                "rules": norm_rules,
            }

    def _ingest_bindings(self, binding_rows):
        for b in binding_rows:
            principal = str(b.get("principal", "")).strip()
            tenant = str(b.get("tenant", "")).strip()
            role = str(b.get("role", "")).strip()
            if not principal or not tenant or not role:
                continue
            try:
                exp = int(b.get("expires_at", 0))
            except (TypeError, ValueError):
                exp = 0
            key = (principal, tenant)
            if key not in self.binding_index:
                self.binding_index[key] = []
            self.binding_index[key].append((role, exp))

    def expand_role_tree(self, root_role):
        if root_role in self.inherit_cache:
            return self.inherit_cache[root_role]
        visited = set()
        ordered = []
        stack = [root_role]
        while stack:
            cur = stack.pop()
            if cur in visited:
                continue
            visited.add(cur)
            if cur not in self.role_map:
                continue
            ordered.append(cur)
            for p in reversed(self.role_map[cur]["parents"]):
                if p not in visited:
                    stack.append(p)
        self.inherit_cache[root_role] = ordered
        return ordered

    def collect_effective_rules(self, principal, tenant, now_ts):
        active_roots = []
        for role_name, exp in self.binding_index.get((principal, tenant), []):
            if now_ts < exp:
                active_roots.append(role_name)
        seen_roles = []
        for root in active_roots:
            for rname in self.expand_role_tree(root):
                if rname not in seen_roles:
                    seen_roles.append(rname)
        # Collect ALL rules from ALL inherited roles. The buggy version keyed a
        # dict by (path, action, priority), so an ALLOW at the same key as a
        # DENY silently overwrote it depending on traversal order; that lets a
        # low-traversal DENY vanish. Every rule must participate in the vote.
        merged = []
        for rname in seen_roles:
            spec = self.role_map.get(rname)
            if not spec:
                continue
            for rule in spec["rules"]:
                merged.append(rule)
        return merged

    def match_single_rule(self, rule, req_path, req_act):
        actions = rule["actions"]
        if "*" not in actions and req_act not in actions:
            return False
        if not rule["wildcard"]:
            return req_path == rule["raw_path"]
        prefix = rule["prefix"]
        if prefix == "/":
            return True
        # Boundary-aware prefix match: match the directory itself or a child
        # path starting with "prefix/". Never let /api/admin/* hit
        # /api/administrator.
        return req_path == prefix or req_path.startswith(prefix + "/")

    def evaluate_query(self, query):
        principal = str(query.get("principal", "")).strip()
        tenant = str(query.get("tenant", "")).strip()
        req_path = _clean_path_token(query.get("path", "/"))
        req_act = str(query.get("action", "")).strip().upper()
        try:
            now_ts = int(query.get("now", 0))
        except (TypeError, ValueError):
            now_ts = 0
        rules = self.collect_effective_rules(principal, tenant, now_ts)
        matched = []
        for rule in rules:
            if self.match_single_rule(rule, req_path, req_act):
                matched.append(rule)
                self.audit_hits += 1
        if not matched:
            return {
                "allowed": False,
                "reason": "NO_MATCH",
                "effective_priority": None,
                "matched_roles": [],
            }
        max_prio = max(r["priority"] for r in matched)
        top_group = [r for r in matched if r["priority"] == max_prio]
        has_deny = any(r["effect"] == "DENY" for r in top_group)
        if has_deny:
            deny_roles = sorted({r["role"] for r in top_group if r["effect"] == "DENY"})
            return {
                "allowed": False,
                "reason": "EXPLICIT_DENY",
                "effective_priority": max_prio,
                "matched_roles": deny_roles,
            }
        allow_roles = sorted({r["role"] for r in top_group})
        return {
            "allowed": True,
            "reason": "ALLOWED",
            "effective_priority": max_prio,
            "matched_roles": allow_roles,
        }


def compile_access_policy(roles: list[dict], bindings: list[dict], queries: list[dict]) -> list[dict]:
    ctx = _PolicyCompileContext(roles, bindings)
    results = []
    for q in queries:
        results.append(ctx.evaluate_query(q))
    return results
```

## BUG_07（缺陷修复）

```python
class _LegacyReplicaMerger:
    def __init__(self):
        self.seen_ops = {}
        self.active_state = {}
        self.tombstone_index = {}
        self.key_watermarks = {}
        self.key_op_counts = {}
        self.audit_stream = []

    def _normalize_entry(self, raw_op):
        if not isinstance(raw_op, dict):
            return None
        op_id = str(raw_op.get("op_id", "")).strip()
        key = str(raw_op.get("key", "")).strip()
        site = str(raw_op.get("site", "")).strip()
        op_type = str(raw_op.get("type", "")).strip().upper()
        if not op_id or not key or op_type not in ("PUT", "DEL"):
            return None
        raw_ts = raw_op.get("ts", 0)
        if isinstance(raw_ts, bool):
            ts_token = "0"
            ts_num = 0
        else:
            ts_str = str(raw_ts).strip()
            ts_token = ts_str
            try:
                ts_num = int(ts_str)
            except ValueError:
                ts_num = 0
        return {
            "op_id": op_id,
            "site": site,
            "ts_raw": ts_token,
            "ts_num": ts_num,
            "key": key,
            "type": op_type,
            "value": raw_op.get("value"),
        }

    def _order_key(self, item):
        # Defect 1 fix: compare timestamps NUMERICALLY, not as strings.
        # "9" > "100" lexicographically would break total order + commutativity.
        return (item["ts_num"], item["site"], item["op_id"])

    def _record_metadata(self, item):
        op_id = item["op_id"]
        if op_id in self.seen_ops:
            return False
        self.seen_ops[op_id] = item
        k = item["key"]
        self.key_op_counts[k] = self.key_op_counts.get(k, 0) + 1
        self.audit_stream.append((k, item["op_id"]))
        return True

    def _apply_put(self, item):
        k = item["key"]
        order_val = self._order_key(item)
        prev = self.key_watermarks.get(k)
        # Defect 2 fix: a PUT may only install a key when its order key is
        # strictly greater than the current watermark. The watermark covers
        # tombstones too, so a late/old PUT can never resurrect a deleted key.
        if prev is not None and order_val <= prev:
            return
        self.active_state[k] = item["value"]
        self.key_watermarks[k] = order_val
        if k in self.tombstone_index:
            del self.tombstone_index[k]

    def _apply_del(self, item):
        k = item["key"]
        order_val = self._order_key(item)
        prev = self.key_watermarks.get(k)
        if prev is not None and order_val <= prev:
            return
        if k in self.active_state:
            del self.active_state[k]
        self.key_watermarks[k] = order_val
        self.tombstone_index[k] = (item["ts_num"], item["site"])

    def ingest_replica(self, entries):
        if not entries:
            return
        for raw in entries:
            item = self._normalize_entry(raw)
            if item is None:
                continue
            if not self._record_metadata(item):
                continue
            if item["type"] == "PUT":
                self._apply_put(item)
            else:
                self._apply_del(item)

    def _prune_empty_entries(self):
        # Tombstone survives only if the winning operation for that key is DEL,
        # i.e. the key is absent from active_state. Remove any stale tombstone
        # whose key was legitimately re-created by a newer PUT.
        dead_keys = [k for k in list(self.tombstone_index.keys()) if k in self.active_state]
        for k in dead_keys:
            del self.tombstone_index[k]

    def _count_conflicts(self):
        total = 0
        for cnt in self.key_op_counts.values():
            if cnt > 1:
                total += cnt - 1
        return total

    def finalize(self):
        self._prune_empty_entries()
        sorted_state = {k: self.active_state[k] for k in sorted(self.active_state)}
        sorted_tombs = {k: self.tombstone_index[k] for k in sorted(self.tombstone_index)}
        return {
            "state": sorted_state,
            "tombstones": sorted_tombs,
            "applied_count": len(self.seen_ops),
            "conflicts": self._count_conflicts(),
        }


def _validate_replica_matrix(replicas):
    if not isinstance(replicas, list):
        return []
    cleaned = []
    for bucket in replicas:
        if isinstance(bucket, list):
            cleaned.append(bucket)
    return cleaned


def sync_crdt_document(replicas: list[list[dict]]) -> dict:
    matrix = _validate_replica_matrix(replicas)
    merger = _LegacyReplicaMerger()
    for replica_ops in matrix:
        merger.ingest_replica(replica_ops)
    return merger.finalize()
```

## BUG_08（缺陷修复）

```python
class _LegacyWorkflowEngine:
    def __init__(self, job_specs, outcomes, max_ticks):
        self.specs = {}
        self.outcomes = outcomes or {}
        self.max_ticks = max(0, int(max_ticks))
        self.state = {}
        self.attempts_used = {}
        self.deps_of = {}
        self.rev_deps = {}
        self.history = []
        self.tick = 0
        self._load_specs(job_specs)

    def _parse_dep(self, raw_dep):
        if isinstance(raw_dep, str):
            return (raw_dep.strip(), "HARD")
        if isinstance(raw_dep, dict):
            did = str(raw_dep.get("id", "")).strip()
            mode = str(raw_dep.get("mode", "HARD")).strip().upper()
            if mode not in ("HARD", "SOFT"):
                mode = "HARD"
            return (did, mode)
        return ("", "HARD")

    def _load_specs(self, job_specs):
        for raw in job_specs:
            jid = str(raw.get("id", "")).strip()
            if not jid:
                continue
            try:
                mr = max(0, int(raw.get("max_retries", 0)))
            except (TypeError, ValueError):
                mr = 0
            try:
                prio = int(raw.get("priority", 0))
            except (TypeError, ValueError):
                prio = 0
            parsed_deps = []
            for d in raw.get("deps", []) or []:
                did, mode = self._parse_dep(d)
                if did:
                    parsed_deps.append((did, mode))
                    self.rev_deps.setdefault(did, []).append((jid, mode))
            self.specs[jid] = {
                "id": jid,
                "max_retries": mr,
                "priority": prio,
            }
            self.deps_of[jid] = parsed_deps
            self.state[jid] = "PENDING"
            self.attempts_used[jid] = 0

    def _cascade_skip_downstream(self, failed_id):
        # Only HARD edges propagate a skip. SOFT dependencies never cause a
        # downstream job to be skipped when their prerequisite fails/ends.
        queue = [failed_id]
        visited = set()
        while queue:
            cur = queue.pop(0)
            if cur in visited:
                continue
            visited.add(cur)
            for child_id, mode in self.rev_deps.get(cur, []):
                if mode != "HARD":
                    continue
                if self.state.get(child_id) in ("PENDING", "RETRYING"):
                    self.state[child_id] = "SKIPPED"
                    queue.append(child_id)

    def _propagate_all_skips(self):
        # A job is skipped only when one of its HARD dependencies has reached a
        # failure terminal state (FAILED/SKIPPED). SOFT dependencies are ignored
        # here entirely -- their terminal state merely unblocks the job.
        changed = True
        while changed:
            changed = False
            for jid, deps in self.deps_of.items():
                if self.state[jid] not in ("PENDING", "RETRYING"):
                    continue
                for did, mode in deps:
                    if mode != "HARD":
                        continue
                    d_state = self.state.get(did)
                    if d_state in ("FAILED", "SKIPPED"):
                        self.state[jid] = "SKIPPED"
                        changed = True
                        break

    def _is_job_ready(self, jid):
        st = self.state[jid]
        if st not in ("PENDING", "RETRYING"):
            return False
        for did, mode in self.deps_of[jid]:
            if did not in self.state:
                return False
            dst = self.state[did]
            if mode == "HARD":
                if dst != "COMPLETED":
                    return False
            else:
                if dst not in ("COMPLETED", "FAILED", "SKIPPED"):
                    return False
        return True

    def _pick_next_ready(self):
        candidates = []
        for jid in self.specs:
            if self._is_job_ready(jid):
                candidates.append((-self.specs[jid]["priority"], jid))
        if not candidates:
            return None
        candidates.sort()
        return candidates[0][1]

    def _execute_one_attempt(self, jid):
        idx = self.attempts_used[jid]
        self.attempts_used[jid] = idx + 1
        self.tick += 1
        outcomes_list = self.outcomes.get(jid, [])
        ok = bool(outcomes_list[idx]) if idx < len(outcomes_list) else False
        if ok:
            self.state[jid] = "COMPLETED"
            self.history.append((self.tick, jid, "OK"))
            return
        self.history.append((self.tick, jid, "FAIL"))
        # A failed attempt while retries remain keeps the job in RETRYING:
        # it is NOT terminal, so downstream HARD-dependent jobs must stay
        # pending. Only a truly terminal FAILED triggers skip propagation.
        if self.attempts_used[jid] <= self.specs[jid]["max_retries"]:
            self.state[jid] = "RETRYING"
        else:
            self.state[jid] = "FAILED"
            self._cascade_skip_downstream(jid)
            self._propagate_all_skips()

    def run(self):
        while self.tick < self.max_ticks:
            self._propagate_all_skips()
            nxt = self._pick_next_ready()
            if nxt is None:
                break
            self._execute_one_attempt(nxt)
        completed = sorted(j for j, s in self.state.items() if s == "COMPLETED")
        failed = sorted(j for j, s in self.state.items() if s == "FAILED")
        skipped = sorted(j for j, s in self.state.items() if s == "SKIPPED")
        return {
            "completed": completed,
            "failed": failed,
            "skipped": skipped,
            "history": self.history,
            "total_ticks": self.tick,
        }


def schedule_cron_jobs_legacy(jobs: list[dict], attempts_outcomes: dict[str, list[bool]], max_global_ticks: int) -> dict:
    cleaned = []
    seen = set()
    if isinstance(jobs, list):
        for item in jobs:
            if isinstance(item, dict) and "id" in item:
                jid = str(item.get("id", "")).strip()
                if jid and jid not in seen:
                    seen.add(jid)
                    cleaned.append(item)
    engine = _LegacyWorkflowEngine(cleaned, attempts_outcomes, max_global_ticks)
    return engine.run()
```

## BUG_09（缺陷修复）

```python
class _ColdChainBinTracker:
    def __init__(self, spec):
        self.cid = str(spec["cid"])
        self.max_weight = float(spec["max_weight"])
        self.max_volume = float(spec["max_volume"])
        self.base_min_temp = int(spec["min_temp"])
        self.base_max_temp = int(spec["max_temp"])
        self.freight_cost = float(spec["freight_cost"])
        self.used_weight = 0.0
        self.used_volume = 0.0
        self.eff_min = self.base_min_temp
        self.eff_max = self.base_max_temp
        self.packed_indices = []  # ORIGINAL item indices, in loading order
        self.packed_skus = []

    def can_fit(self, item):
        w = float(item["weight"])
        v = float(item["volume"])
        if w <= 0 or v <= 0:
            return False
        imin = int(item["min_temp"])
        imax = int(item["max_temp"])
        if imin > imax:
            return False
        if self.used_weight + w > self.max_weight + 1e-9:
            return False
        if self.used_volume + v > self.max_volume + 1e-9:
            return False
        # The item must intersect the CURRENT effective temperature window,
        # which is the intersection of the container and every already-packed
        # item -- not merely the container's own range or the first item's.
        if max(self.eff_min, imin) > min(self.eff_max, imax):
            return False
        return True

    def add_item(self, orig_idx, item):
        w = float(item["weight"])
        v = float(item["volume"])
        imin = int(item["min_temp"])
        imax = int(item["max_temp"])
        self.used_weight += w
        self.used_volume += v
        self.packed_indices.append(orig_idx)
        self.packed_skus.append(str(item["sku"]))
        # Narrow the shared temperature window immediately and persistently.
        self.eff_min = max(self.eff_min, imin)
        self.eff_max = min(self.eff_max, imax)


class _LegacyColdChainPlanner:
    def __init__(self, items, containers):
        self.raw_items = list(items or [])
        self.bins = []
        for c in containers or []:
            if int(c["min_temp"]) <= int(c["max_temp"]):
                self.bins.append(_ColdChainBinTracker(c))
        self.sorted_work = []
        self.unassigned_skus = []
        self.alloc_by_pos = {}

    def _prepare_sorted_queue(self):
        indexed = []
        for pos, it in enumerate(self.raw_items):
            indexed.append((pos, it))
        indexed.sort(key=lambda pair: (-float(pair[1]["weight"]), -float(pair[1]["volume"]), str(pair[1]["sku"])))
        self.sorted_work = indexed

    def _pack_all(self):
        for orig_pos, it in self.sorted_work:
            placed = False
            for tracker in self.bins:
                if tracker.can_fit(it):
                    # Store the ORIGINAL index so freight shares bind to the
                    # correct item; using the sorted position mislabels skus.
                    tracker.add_item(orig_pos, it)
                    placed = True
                    break
            if not placed:
                self.unassigned_skus.append(str(it["sku"]))

    def _compute_freight_shares(self):
        for tracker in self.bins:
            if not tracker.packed_indices:
                continue
            total_w = tracker.used_weight
            running = 0.0
            count = len(tracker.packed_indices)
            for i, ref_idx in enumerate(tracker.packed_indices):
                item = self.raw_items[ref_idx]
                if i == count - 1:
                    share = round(tracker.freight_cost - running, 4)
                else:
                    share = round(tracker.freight_cost * (float(item["weight"]) / total_w), 4)
                    running += share
                self.alloc_by_pos[str(item["sku"])] = (tracker.cid, share)

    def _build_loads_report(self):
        loads = {}
        total_freight = 0.0
        for tracker in self.bins:
            if tracker.packed_skus:
                total_freight += tracker.freight_cost
            loads[tracker.cid] = {
                "skus": list(tracker.packed_skus),
                "used_weight": round(tracker.used_weight, 4),
                "used_volume": round(tracker.used_volume, 4),
                "effective_temp_range": (tracker.eff_min, tracker.eff_max),
            }
        return loads, round(total_freight, 4)

    def execute(self):
        self._prepare_sorted_queue()
        self._pack_all()
        self._compute_freight_shares()
        loads, total_freight = self._build_loads_report()
        assignments = []
        for sku in sorted(self.alloc_by_pos):
            cid, cost = self.alloc_by_pos[sku]
            assignments.append({"sku": sku, "cid": cid, "allocated_freight": cost})
        return {
            "assignments": assignments,
            "unassigned": sorted(self.unassigned_skus),
            "container_loads": loads,
            "total_freight": total_freight,
        }


def pack_shipping_containers(items: list[dict], containers: list[dict]) -> dict:
    clean_items = []
    for row in items or []:
        if isinstance(row, dict) and "sku" in row and "weight" in row and "volume" in row:
            clean_items.append(row)
    clean_bins = []
    for row in containers or []:
        if isinstance(row, dict) and "cid" in row and "max_weight" in row and "max_volume" in row:
            clean_bins.append(row)
    return _LegacyColdChainPlanner(clean_items, clean_bins).execute()
```

## BUG_10（缺陷修复）

```python
class _EventJournalState:
    def __init__(self, snapshot):
        self.last_seq = 0
        self.balances = {}
        self.seen_keys = set()
        self.applied_seqs = []
        self.deduped_keys = []
        self.rejected_seqs = []
        self.pending_buffer = {}
        self._restore(snapshot)

    def _restore(self, snapshot):
        if not snapshot:
            return
        self.last_seq = int(snapshot.get("last_seq", 0))
        raw_bal = snapshot.get("balances", {}) or {}
        # Copy balances into a NEW dict; never mutate the input snapshot.
        for acct, val in raw_bal.items():
            self.balances[str(acct)] = int(val)
        # Defect fix: inherit the full set of idempotency keys from the
        # snapshot so retried events with an old key are still deduped.
        for key in snapshot.get("seen_keys", []) or []:
            k = str(key).strip()
            if k:
                self.seen_keys.add(k)

    def _record_stale_event(self, ev):
        key = str(ev.get("idempotency_key", "")).strip()
        if key and key in self.seen_keys:
            self.deduped_keys.append(key)

    def _apply_ordered_event(self, ev):
        seq = int(ev["seq"])
        key = str(ev.get("idempotency_key", "")).strip()
        acct = str(ev.get("account", "")).strip()
        delta = int(ev.get("delta", 0))
        kind = str(ev.get("kind", "")).strip().upper()
        if key and key in self.seen_keys:
            self.deduped_keys.append(key)
            self.last_seq = seq
            return
        if key:
            self.seen_keys.add(key)
        cur_bal = self.balances.get(acct, 0)
        accepted = True
        if kind == "DEPOSIT":
            if delta >= 0:
                self.balances[acct] = cur_bal + delta
            else:
                accepted = False
        elif kind == "WITHDRAW":
            if delta < 0 and cur_bal + delta >= 0:
                self.balances[acct] = cur_bal + delta
            else:
                accepted = False
        elif kind == "ADJUST":
            self.balances[acct] = cur_bal + delta
        else:
            accepted = False
        self.applied_seqs.append(seq)
        if not accepted:
            self.rejected_seqs.append(seq)
        self.last_seq = seq

    def _drain_contiguous(self):
        # Only ever advance across gap-free consecutive sequence numbers.
        # Never skip a missing seq, regardless of how large the backlog is.
        while (self.last_seq + 1) in self.pending_buffer:
            nxt = self.pending_buffer.pop(self.last_seq + 1)
            self._apply_ordered_event(nxt)

    def process_event(self, ev, window_limit):
        seq = int(ev.get("seq", 0))
        if seq <= self.last_seq:
            self._record_stale_event(ev)
            return
        if seq == self.last_seq + 1:
            self._apply_ordered_event(ev)
            self._drain_contiguous()
        else:
            # Future/out-of-order event: buffer it (first delivery wins).
            # max_reorder_window is only a hint; exceeding it must NOT force
            # application across a gap.
            if seq not in self.pending_buffer:
                self.pending_buffer[seq] = ev

    def export_state(self):
        return {
            "last_seq": self.last_seq,
            "balances": {k: self.balances[k] for k in sorted(self.balances)},
            "applied_seqs": list(self.applied_seqs),
            "deduped_keys": list(self.deduped_keys),
            "rejected_seqs": list(self.rejected_seqs),
            "stalled_seqs": sorted(self.pending_buffer.keys()),
        }


def _sanitize_event_stream(events):
    cleaned = []
    for ev in events or []:
        if not isinstance(ev, dict):
            continue
        if "seq" not in ev:
            continue
        try:
            int(ev["seq"])
        except (TypeError, ValueError):
            continue
        cleaned.append(ev)
    return cleaned


def _normalize_window_limit(max_reorder_window):
    try:
        w = int(max_reorder_window)
    except (TypeError, ValueError):
        w = 1
    return max(1, w)


def replay_event_store(snapshot: dict | None, events: list[dict], max_reorder_window: int) -> dict:
    journal = _EventJournalState(snapshot)
    limit = _normalize_window_limit(max_reorder_window)
    stream = _sanitize_event_stream(events)
    for ev in stream:
        journal.process_event(ev, limit)
    return journal.export_state()
```

## ENG_01（工程实践）

```python
import re
from typing import Iterable

_HEADER_RE = re.compile(
    r"^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z)\s+"
    r"(INFO|WARN|ERROR|DEBUG)\s+"
    r"\[([A-Za-z0-9_.-]+)\]\s+"
    r"(.*)$"
)

# A field key starts at the beginning of the message or right after whitespace.
# Value is either a double-quoted token (with \" and \\ escapes) or a run of
# non-whitespace characters.
_FIELD_RE = re.compile(r'(?<!\S)([A-Za-z0-9_.-]+)=("(?:[^"\\]|\\.)*"|\S*)')
_ESCAPE_RE = re.compile(r'\\(["\\])')


def _decode_value(raw: str) -> str:
    if len(raw) >= 2 and raw[0] == '"' and raw[-1] == '"':
        inner = raw[1:-1]
        return _ESCAPE_RE.sub(r"\1", inner)
    return raw


def parse_multiline_logs(
    lines: Iterable[str],
    max_stack_lines: int = 50,
    redact_keys: set[str] | None = None,
) -> list[dict]:
    results: list[dict] = []
    current: dict | None = None
    max_stack_lines = max(0, int(max_stack_lines))
    redact_lower = {str(k).lower() for k in redact_keys} if redact_keys else None

    for raw_line in lines:
        line = raw_line.rstrip("\r\n")
        m = _HEADER_RE.match(line)
        if m is None:
            # Continuation line: ignore until the first valid header appeared.
            if current is None:
                continue
            stack = current["stack"]
            if len(stack) < max_stack_lines:
                stack.append(line)
            else:
                current["dropped_lines"] += 1
                current["truncated"] = True
            continue

        # A fresh header finalizes the previous record.
        if current is not None:
            results.append(current)

        ts, level, logger, raw_msg = m.group(1), m.group(2), m.group(3), m.group(4)
        fields: dict[str, str] = {}

        def repl(fm):
            key = fm.group(1)
            raw_val = fm.group(2)
            value = _decode_value(raw_val)
            if redact_lower is not None and key.lower() in redact_lower:
                fields[key] = "***"
                return key + "=***"
            fields[key] = value
            return fm.group(0)

        message = _FIELD_RE.sub(repl, raw_msg)
        current = {
            "ts": ts,
            "level": level,
            "logger": logger,
            "message": message,
            "fields": fields,
            "stack": [],
            "truncated": False,
            "dropped_lines": 0,
        }

    if current is not None:
        results.append(current)
    return results
```

## ENG_02（工程实践）

```python
import re

_INT_RE = re.compile(r"^[+-]?[0-9][0-9_]*$")
_FLOAT_RE = re.compile(r"^[+-]?(?:[0-9][0-9_]*)?\.[0-9][0-9_]*(?:[eE][+-]?[0-9]+)?$")


def _strip_comment(line: str) -> str:
    """Remove # ... to end of line, but not inside quoted strings."""
    quote = None
    escaped = False
    for i, ch in enumerate(line):
        if quote is not None:
            if quote == '"' and escaped:
                escaped = False
                continue
            if quote == '"' and ch == "\\":
                escaped = True
                continue
            if ch == quote:
                quote = None
        else:
            if ch in ('"', "'"):
                quote = ch
            elif ch == "#":
                return line[:i]
    return line


class _Parser:
    def __init__(self):
        self.errors = []

    def err(self, lineno, msg):
        self.errors.append(f"line {lineno}: {msg}")

    def parse_value(self, text, lineno):
        text = text.strip()
        if not text:
            self.err(lineno, "missing value")
            return None
        if text[0] == '"':
            return self._parse_string(text, lineno, '"')
        if text[0] == "'":
            return self._parse_string(text, lineno, "'")
        if text.startswith("["):
            return self._parse_array(text, lineno)
        if text == "true":
            return True
        if text == "false":
            return False
        if _INT_RE.match(text):
            return int(text.replace("_", ""))
        if _FLOAT_RE.match(text):
            f = float(text.replace("_", ""))
            # A token containing '.' is a float even if integral (3.0).
            return f
        self.err(lineno, f"invalid value {text!r}")
        return None

    def _parse_string(self, text, lineno, quote):
        # text starts with quote
        out = []
        i = 1
        n = len(text)
        while i < n:
            ch = text[i]
            if quote == '"' and ch == "\\":
                if i + 1 >= n:
                    self.err(lineno, "unterminated escape in string")
                    return "".join(out)
                nxt = text[i + 1]
                mapping = {'"': '"', "\\": "\\", "n": "\n", "t": "\t"}
                if nxt not in mapping:
                    self.err(lineno, f"invalid escape \\{nxt}")
                    out.append(nxt)
                else:
                    out.append(mapping[nxt])
                i += 2
                continue
            if ch == quote:
                rest = text[i + 1:].strip()
                if rest:
                    self.err(lineno, f"unexpected trailing characters after string: {rest!r}")
                return "".join(out)
            out.append(ch)
            i += 1
        self.err(lineno, "unterminated string")
        return "".join(out)

    def _parse_array(self, text, lineno):
        vals, i, n = [], 1, len(text)
        while True:
            while i < n and text[i] in " \t":
                i += 1
            if i >= n:
                self.err(lineno, "unterminated array")
                break
            if text[i] == "]":
                i += 1
                if text[i:].strip():
                    self.err(lineno, "unexpected trailing characters after array")
                break
            if text[i] == ",":
                i += 1
                continue
            if text[i] in ('"', "'"):
                val, consumed = self._scan_string_item(text, i, lineno)
                i = consumed
            elif text[i] == "[":
                depth, j = 1, i + 1
                while j < n and depth:
                    if text[j] == "[":
                        depth += 1
                    elif text[j] == "]":
                        depth -= 1
                    j += 1
                if depth:
                    self.err(lineno, "unterminated nested array")
                    break
                val = self.parse_value(text[i:j], lineno)
                i = j
            else:
                j = i
                while j < n and text[j] not in ",]":
                    j += 1
                val = self.parse_value(text[i:j], lineno)
                i = j
            vals.append(val)
            while i < n and text[i] in " \t":
                i += 1
            if i < n and text[i] == ",":
                i += 1
            elif i < n and text[i] == "]":
                i += 1
                if text[i:].strip():
                    self.err(lineno, "unexpected trailing characters after array")
                break
            elif i >= n:
                self.err(lineno, "unterminated array")
                break
            else:
                self.err(lineno, "expected ',' or ']' in array")
                break
        return vals

    def _scan_string_item(self, text, start, lineno):
        quote = text[start]
        out = []
        i = start + 1
        n = len(text)
        while i < n:
            ch = text[i]
            if quote == '"' and ch == "\\":
                if i + 1 >= n:
                    self.err(lineno, "unterminated escape")
                    return "".join(out), n
                nxt = text[i + 1]
                mapping = {'"': '"', "\\": "\\", "n": "\n", "t": "\t"}
                out.append(mapping.get(nxt, nxt))
                if nxt not in mapping:
                    self.err(lineno, f"invalid escape \\{nxt}")
                i += 2
                continue
            if ch == quote:
                return "".join(out), i + 1
            out.append(ch)
            i += 1
        self.err(lineno, "unterminated string in array")
        return "".join(out), n


def _get_or_create_section(data, parts, lineno, parser, declared):
    cur = data
    keypath = []
    for idx, part in enumerate(parts):
        if not part:
            parser.err(lineno, "empty section segment")
            return None
        keypath.append(part)
        path = ".".join(keypath)
        if part in cur:
            existing = cur[part]
            if not isinstance(existing, dict):
                parser.err(lineno, f"section conflicts with existing key {path!r}")
                return None
        else:
            if path in declared:
                # parent implicitly created before its child header: fine
                pass
            cur[part] = {}
        if idx < len(parts) - 1 and path in declared:
            # Re-opening a parent that was explicitly declared is allowed only
            # as an ancestor, not as a duplicate header of the same path.
            pass
        cur = cur[part]
    path = ".".join(parts)
    if path in declared:
        parser.err(lineno, f"duplicate section {path!r}")
        return None
    declared.add(path)
    return cur


def _flatten_leaves(data, prefix=""):
    leaves = {}
    for k, v in data.items():
        path = f"{prefix}.{k}" if prefix else k
        if isinstance(v, dict):
            leaves.update(_flatten_leaves(v, path))
        else:
            leaves[path] = v
    return leaves


def _type_ok(value, expected):
    if expected == "str":
        return isinstance(value, str)
    if expected == "int":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "float":
        return isinstance(value, float)
    if expected == "bool":
        return isinstance(value, bool)
    if expected == "list":
        return isinstance(value, list)
    return False


def validate_toml_schema(config_text: str, schema: dict[str, dict]) -> dict:
    parser = _Parser()
    data = {}
    declared_sections = set()
    current = data
    keys_by_scope = {}

    for lineno, raw in enumerate(config_text.splitlines(), start=1):
        line = _strip_comment(raw).strip()
        if not line:
            continue
        if line.startswith("["):
            if not line.endswith("]"):
                parser.err(lineno, "unterminated section header")
                continue
            inner = line[1:-1].strip()
            parts = [p.strip() for p in inner.split(".")]
            if any(not p for p in parts):
                parser.err(lineno, "empty section segment in header")
                continue
            sec = _get_or_create_section(data, parts, lineno, parser, declared_sections)
            if sec is not None:
                current = sec
            continue
        if "=" not in line:
            parser.err(lineno, "expected key = value")
            continue
        key_raw, val_raw = line.split("=", 1)
        key = key_raw.strip()
        if not key or any(c in key for c in ' \t"\'[]'):
            parser.err(lineno, f"invalid key {key!r}")
            continue
        scope = keys_by_scope.setdefault(id(current), set())
        if key in scope:
            parser.err(lineno, f"duplicate key {key!r} in this section")
            continue
        scope.add(key)
        current[key] = parser.parse_value(val_raw, lineno)

    errors = parser.errors

    # Defaults + required + validation along schema paths.
    for path, rules in schema.items():
        missing = True
        cur = data
        parts = path.split(".")
        for p in parts[:-1]:
            if isinstance(cur, dict) and p in cur and isinstance(cur[p], dict):
                cur = cur[p]
            else:
                break
        else:
            if parts[-1] in cur:
                missing = False
                value = cur[parts[-1]]
        if missing:
            if "default" in rules:
                node = data
                for p in parts[:-1]:
                    if p not in node or not isinstance(node[p], dict):
                        node[p] = {}
                    node = node[p]
                node[parts[-1]] = rules["default"]
                missing = False
            elif rules.get("required", False):
                errors.append(f"missing required key {path!r}")
                continue
        if missing:
            continue
        value = node_get(data, path)
        expected = rules.get("type")
        if expected is not None and not _type_ok(value, expected):
            errors.append(f"{path!r}: expected type {expected}, got {type(value).__name__}")
            continue
        if "min" in rules or "max" in rules:
            lo, hi = rules.get("min"), rules.get("max")
            measure = value if isinstance(value, (int, float)) and not isinstance(value, bool) else (
                len(value) if isinstance(value, (str, list)) else None
            )
            if measure is not None:
                if lo is not None and measure < lo:
                    errors.append(f"{path!r}: value {measure!r} below min {lo!r}")
                if hi is not None and measure > hi:
                    errors.append(f"{path!r}: value {measure!r} above max {hi!r}")
        if "choices" in rules:
            try:
                allowed = set(rules["choices"])
                ok = value in allowed
            except TypeError:
                ok = value in rules["choices"]
            if not ok:
                errors.append(f"{path!r}: value {value!r} not in choices")

    leaves = _flatten_leaves(data)
    unknown = sorted(p for p in leaves if p not in schema)

    return {
        "valid": len(errors) == 0,
        "data": data,
        "errors": errors,
        "unknown_keys": unknown,
    }


def node_get(data, path):
    cur = data
    for p in path.split("."):
        cur = cur[p]
    return cur
```

## ENG_03（工程实践）

```python
import copy


def run_order_fsm(orders: dict[str, dict], commands: list[dict]) -> dict:
    state = {
        oid: {
            "state": o["state"],
            "amount": o["amount"],
            "paid": o["paid"],
            "refunded": o["refunded"],
            "version": o["version"],
        }
        for oid, o in orders.items()
    }
    # Per-order auxiliary data for in-flight refund requests (not part of output).
    pending = {}  # oid -> {"amount": int, "base_state": str}
    seen = {}     # cmd_id -> {"state":..., "version":...} snapshot at first completion
    results = []

    def snapshot(oid):
        if oid is None:
            return None, None
        o = state[oid]
        return o["state"], o["version"]

    for cmd in commands:
        cid = cmd.get("cmd_id")
        if cid in seen:
            oid = cmd.get("order_id")
            st, ver = snapshot(oid if oid in state else None)
            results.append({"cmd_id": cid, "status": "IDEMPOTENT_HIT", "state": st, "version": ver})
            continue

        oid = cmd.get("order_id")
        if oid not in state:
            results.append({"cmd_id": cid, "status": "NOT_FOUND", "state": None, "version": None})
            seen[cid] = True
            continue
        o = state[oid]
        exp = cmd.get("expected_version")
        if exp is not None and exp != o["version"]:
            results.append({"cmd_id": cid, "status": "CONFLICT", "state": o["state"], "version": o["version"]})
            seen[cid] = True
            continue

        event = cmd.get("event")
        payload = cmd.get("payload") or {}
        cur = o["state"]
        status = None

        if event == "PAY":
            if cur != "CREATED":
                status = "INVALID_TRANSITION"
            else:
                p_amt = payload.get("amount", 0)
                if not isinstance(p_amt, int) or isinstance(p_amt, bool) or p_amt <= 0:
                    status = "GUARD_FAILED"
                else:
                    o["paid"] += p_amt
                    o["version"] += 1
                    if o["paid"] >= o["amount"]:
                        o["state"] = "PAID"
                        status = "OK"
                    else:
                        status = "PARTIAL_PAY"

        elif event == "CANCEL":
            if cur != "CREATED":
                status = "INVALID_TRANSITION"
            elif o["paid"] != 0:
                status = "GUARD_FAILED"
            else:
                o["state"] = "CANCELLED"
                o["version"] += 1
                status = "OK"

        elif event == "PACK":
            if cur != "PAID":
                status = "INVALID_TRANSITION"
            else:
                o["state"] = "PACKED"
                o["version"] += 1
                status = "OK"

        elif event == "SHIP":
            if cur != "PACKED":
                status = "INVALID_TRANSITION"
            else:
                tracking = payload.get("tracking")
                if not isinstance(tracking, str) or not tracking.strip():
                    status = "GUARD_FAILED"
                else:
                    o["state"] = "SHIPPED"
                    o["version"] += 1
                    status = "OK"

        elif event == "DELIVER":
            if cur != "SHIPPED":
                status = "INVALID_TRANSITION"
            else:
                o["state"] = "DELIVERED"
                o["version"] += 1
                status = "OK"

        elif event == "REQUEST_REFUND":
            if cur not in ("PAID", "PACKED", "DELIVERED", "PARTIAL_REFUNDED"):
                status = "INVALID_TRANSITION"
            else:
                r_amt = payload.get("amount", 0)
                if not isinstance(r_amt, int) or isinstance(r_amt, bool) or not (0 < r_amt <= o["paid"] - o["refunded"]):
                    status = "GUARD_FAILED"
                else:
                    pending[oid] = {"amount": r_amt, "base_state": cur}
                    o["state"] = "REFUNDING"
                    o["version"] += 1
                    status = "OK"

        elif event == "APPROVE_REFUND":
            if cur != "REFUNDING":
                status = "INVALID_TRANSITION"
            else:
                info = pending.pop(oid, {"amount": 0, "base_state": cur})
                o["refunded"] += info["amount"]
                o["version"] += 1
                o["state"] = "REFUNDED" if o["refunded"] >= o["paid"] else "PARTIAL_REFUNDED"
                status = "OK"

        elif event == "REJECT_REFUND":
            if cur != "REFUNDING":
                status = "INVALID_TRANSITION"
            else:
                info = pending.pop(oid, {"amount": 0, "base_state": cur})
                o["state"] = info["base_state"]
                o["version"] += 1
                status = "OK"

        else:
            status = "INVALID_TRANSITION"

        st, ver = snapshot(oid)
        results.append({"cmd_id": cid, "status": status, "state": st, "version": ver})
        seen[cid] = True

    return {"orders": state, "results": results}
```

## ENG_04（工程实践）

```python
def _prune(dq, ts, window_ms):
    """Drop entries with t <= ts - window_ms. Returns list of (t, cost)."""
    cutoff = ts - window_ms
    while dq and dq[0][0] <= cutoff:
        dq.pop(0)
    return dq


def _used(dq):
    return sum(c for _, c in dq)


def simulate_distributed_limiter(
    policies: dict[str, dict],
    global_cap: tuple[int, int],
    requests: list[dict],
) -> list[dict]:
    gw_ms, g_limit = global_cap
    default_policy = policies.get("default")
    g_dq = []  # global sliding window list of (ts, cost), time non-decreasing
    t_dqs = {}       # tenant -> deque of (ts, cost)
    burst_avail = {}  # tenant -> current burst allowance
    out = []

    for req in requests:
        ts = req["ts"]
        tenant = req["tenant"]
        route = req.get("route", "")
        _prune(g_dq, ts, gw_ms)
        g_used = _used(g_dq)

        policy = policies.get(tenant, default_policy)
        if policy is None:
            out.append({
                "tenant": tenant, "ts": ts, "cost": 0,
                "allowed": False, "blocked_by": "NO_POLICY",
                "retry_after_ms": -1, "remaining_tenant": 0,
            })
            continue

        window_ms = policy["window_ms"]
        limit = policy["limit"]
        burst = policy["burst"]
        cost = policy.get("cost_map", {}).get(route, 1)

        dq = t_dqs.setdefault(tenant, [])
        _prune(dq, ts, window_ms)
        tenant_used = _used(dq)

        # Burst refill: if this tenant's active window cost naturally dropped
        # to zero, its burst allowance is restored to full.
        if tenant_used == 0:
            burst_avail[tenant] = burst
        if tenant not in burst_avail:
            burst_avail[tenant] = burst
        b_avail = burst_avail[tenant]

        rem_tenant = max(0, limit - tenant_used) + b_avail

        if cost > limit + burst or cost > g_limit:
            out.append({
                "tenant": tenant, "ts": ts, "cost": cost,
                "allowed": False, "blocked_by": "EXCEEDS_MAX_COST",
                "retry_after_ms": -1, "remaining_tenant": rem_tenant,
            })
            continue

        already_over = max(0, tenant_used - limit)
        new_over = max(0, tenant_used + cost - limit)
        delta_burst = new_over - already_over
        tenant_ok = delta_burst <= b_avail
        global_ok = g_used + cost <= g_limit

        if tenant_ok and global_ok:
            dq.append((ts, cost))
            g_dq.append((ts, cost))
            burst_avail[tenant] = b_avail - delta_burst
            out.append({
                "tenant": tenant, "ts": ts, "cost": cost,
                "allowed": True, "blocked_by": None,
                "retry_after_ms": 0, "remaining_tenant": 0,
            })
            continue

        # Blocked: do NOT record this request in any window.
        if not tenant_ok:
            blocked = "TENANT"
        else:
            blocked = "GLOBAL"

        # ---- tenant-side retry delay ----
        dt_tenant = None
        # (1) earliest time when enough early entries expire so that
        #     new_used <= limit + b_avail - cost. Only when base is feasible.
        target = limit + b_avail - cost
        if target <= tenant_used:
            # Need to shed tenant_used - target cost from the front.
            need = tenant_used - target
            shed = 0
            candidate = None
            for i, (t, c) in enumerate(dq):
                shed += c
                if shed >= need:
                    # entry i expires at ts = t + window_ms (prune removes t <= ts-window_ms)
                    candidate = (t + window_ms) - ts
                    break
            if candidate is not None:
                dt_tenant = max(0, candidate)
        # (2) full reset when all current entries expire -> burst restored.
        if dq:
            full_reset = (dq[-1][0] + window_ms) - ts
            dt_tenant = full_reset if dt_tenant is None else min(dt_tenant, max(0, full_reset))
        if dt_tenant is None:
            dt_tenant = 0

        # ---- global-side retry delay ----
        dt_global = 0
        g_need_cost = g_used + cost - g_limit  # amount of global cost to shed
        if g_need_cost > 0:
            shed = 0
            for i, (t, c) in enumerate(g_dq):
                shed += c
                if shed >= g_need_cost:
                    dt_global = max(0, (t + gw_ms) - ts)
                    break

        retry = max(dt_tenant, dt_global)
        out.append({
            "tenant": tenant, "ts": ts, "cost": cost,
            "allowed": False, "blocked_by": blocked,
            "retry_after_ms": retry, "remaining_tenant": rem_tenant,
        })

    return out
```

## ENG_05（工程实践）

```python
from collections import OrderedDict


def _shard_id(key, num_shards):
    return sum(b * (idx + 1) for idx, b in enumerate(key.encode("utf-8"))) % num_shards


def run_sharded_lru_ttl_cache(
    num_shards: int,
    shard_capacity: int,
    default_ttl_ms: int,
    ops: list[dict],
) -> dict:
    n = max(1, int(num_shards))
    shards = [OrderedDict() for _ in range(n)]  # key -> (value, expires_at)
    get_results = []
    hits = misses = evictions = expirations = 0

    def expired(entry, ts):
        return ts >= entry[1]

    for op in ops:
        kind = op["op"]
        ts = op["ts"]

        if kind == "SET":
            key = op["key"]
            sid = _shard_id(key, n)
            od = shards[sid]
            ttl = default_ttl_ms if op.get("ttl_ms") is None else int(op["ttl_ms"])
            # Clean an expired residual of this key first.
            if key in od and expired(od[key], ts):
                del od[key]
                expirations += 1
            if ttl <= 0 or shard_capacity <= 0:
                # Remove an existing live key if present, then do not store.
                if key in od:
                    del od[key]
                continue
            expires_at = ts + ttl
            if key in od:
                # Refresh existing live entry, move to MRU, TTL not extended beyond new set.
                od[key] = (op["value"], expires_at)
                od.move_to_end(key)
                continue
            # New insertion: make room.
            if len(od) >= shard_capacity:
                # First purge ALL expired entries in this shard.
                for k in [k for k, v in od.items() if expired(v, ts)]:
                    del od[k]
                    expirations += 1
                if len(od) >= shard_capacity:
                    # Still full: evict exactly one LRU live entry.
                    od.popitem(last=False)
                    evictions += 1
            od[key] = (op["value"], expires_at)

        elif kind == "GET":
            key = op["key"]
            sid = _shard_id(key, n)
            od = shards[sid]
            entry = od.get(key)
            if entry is not None:
                if expired(entry, ts):
                    del od[key]
                    expirations += 1
                    misses += 1
                    get_results.append(None)
                else:
                    hits += 1
                    od.move_to_end(key)  # MRU, but TTL unchanged
                    get_results.append(entry[0])
            else:
                misses += 1
                get_results.append(None)

        elif kind == "DEL":
            key = op["key"]
            sid = _shard_id(key, n)
            od = shards[sid]
            entry = od.get(key)
            if entry is not None:
                if expired(entry, ts):
                    expirations += 1
                del od[key]

        elif kind == "PURGE_EXPIRED":
            for od in shards:
                for k in [k for k, v in od.items() if expired(v, ts)]:
                    del od[k]
                    expirations += 1

    return {
        "get_results": get_results,
        "hits": hits,
        "misses": misses,
        "evictions": evictions,
        "expirations": expirations,
        "shard_sizes": [len(od) for od in shards],
    }
```

## ENG_06（工程实践）

```python
from datetime import datetime, timedelta, timezone


def _parse_field(text, lo, hi, dow=False):
    text = text.strip()
    values = set()
    for part in text.split(","):
        part = part.strip()
        if not part:
            continue
        step = 1
        if "/" in part:
            part, s = part.split("/", 1)
            step = int(s)
            if step <= 0:
                step = 1
        if part == "*":
            start, end = lo, hi
        elif "-" in part:
            a, b = part.split("-", 1)
            start, end = int(a), int(b)
        else:
            start = end = int(part)
        v = start
        while v <= end:
            values.add(v)
            v += step
    if dow:
        normalized = set()
        for v in values:
            normalized.add(7 if v == 0 else v)  # Sunday 0 -> 7
        values = normalized
    return values


def _parse_iso(s):
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def _fmt(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def next_cron_occurrences(
    cron_expr: str,
    start_utc_iso: str,
    tz_rule: dict,
    count: int,
    spring_policy: str = "skip",
) -> list[str]:
    if count <= 0:
        return []
    parts = cron_expr.split()
    if len(parts) != 5:
        return []
    minutes = _parse_field(parts[0], 0, 59)
    hours = _parse_field(parts[1], 0, 23)
    doms = _parse_field(parts[2], 1, 31)
    months = _parse_field(parts[3], 1, 12)
    dows = _parse_field(parts[4], 0, 7, dow=True)  # Sunday=7
    dom_star = parts[2].strip() == "*"
    dow_star = parts[4].strip() == "*"

    base_off = int(tz_rule["base_offset_min"])
    dst_off = int(tz_rule["dst_offset_min"])
    spring = tz_rule.get("spring_utc")
    fall = tz_rule.get("fall_utc")
    spring_dt = _parse_iso(spring) if spring else None
    fall_dt = _parse_iso(fall) if fall else None
    has_dst = (
        spring_dt is not None and fall_dt is not None
        and spring_dt != fall_dt and dst_off != base_off
    )

    def offset_at(dt):
        if has_dst and spring_dt <= dt < fall_dt:
            return dst_off
        return base_off

    start = _parse_iso(start_utc_iso).replace(second=0, microsecond=0)
    end_limit = start + timedelta(days=40 * 366)
    results = []
    seen = set()
    gap = dst_off - base_off

    # Spring-forward missing local window boundaries (in local wall minutes).
    gap_local_start = spring_dt + timedelta(minutes=base_off) if has_dst else None
    gap_local_end = spring_dt + timedelta(minutes=dst_off) if has_dst else None
    spring_shift_added = False

    def local_cron_match(local_dt):
        if local_dt.month not in months:
            return False
        cron_dow = (local_dt.weekday() + 1) % 7  # Sunday=0
        dow_hit = (7 if cron_dow == 0 else cron_dow) in dows
        dom_hit = local_dt.day in doms
        if dom_star and dow_star:
            date_ok = True
        elif dom_star:
            date_ok = dow_hit
        elif dow_star:
            date_ok = dom_hit
        else:
            date_ok = dom_hit or dow_hit
        return date_ok

    # Iterate day by day over UTC. For the relevant local hours on each day,
    # check both possible offsets (handles DST overlap / gap deterministically).
    day = start.replace(hour=0, minute=0, second=0, microsecond=0)
    while day <= end_limit and len(results) < count:
        # Candidate local hours to consider for this UTC day; offsets may shift
        # the wall date by a day, so span a slightly wider hour set.
        for hh in range(24):
            if hh not in hours:
                continue
            for mm in sorted(minutes):
                local_dt = day + timedelta(hours=hh, minutes=mm)
                if not local_cron_match(local_dt):
                    continue
                # Spring-forward gap: this wall time does not exist in real time.
                # Handle it before offset validation (no UTC instant maps to it).
                if has_dst and gap_local_start <= local_dt < gap_local_end:
                    if spring_policy == "skip":
                        continue
                    if spring_policy == "shift_forward" and not spring_shift_added:
                        key = _fmt(spring_dt)
                        if key not in seen and spring_dt > start:
                            seen.add(key)
                            results.append(key)
                        spring_shift_added = True
                    continue
                # Solve local = utc + off => utc = local - off, for each offset.
                for off in ({base_off, dst_off} if has_dst else {base_off}):
                    utc_dt = local_dt - timedelta(minutes=off)
                    if utc_dt <= start or utc_dt >= end_limit:
                        continue
                    # The offset must actually be in effect at this UTC instant.
                    if offset_at(utc_dt) != off:
                        continue
                    # Fall overlap: a wall time occurs twice. Emit only the first
                    # pass (dst offset, fold=0); the base-offset second pass is
                    # detected because one gap earlier was still under DST.
                    if has_dst and off == base_off:
                        prev = utc_dt - timedelta(minutes=gap)
                        if offset_at(prev) == dst_off:
                            continue
                    key = _fmt(utc_dt)
                    if key not in seen:
                        seen.add(key)
                        results.append(key)
        day += timedelta(days=1)

    results.sort()
    return results[:count]
```

## ENG_07（工程实践）

```python
import csv
import io


def _parse(csv_text, key_cols):
    reader = csv.reader(io.StringIO(csv_text))
    rows = list(reader)
    if not rows:
        return [], {}
    header = rows[0]
    idx = {name: i for i, name in enumerate(header)}
    records = {}
    for row in rows[1:]:
        if not row:
            continue
        rec = {name: row[i] if i < len(row) else "" for name, i in idx.items()}
        pk = tuple(rec.get(c, "") for c in key_cols)
        records[pk] = rec
    return header, records


def diff_and_patch_csv_streams(
    base_csv: str,
    left_csv: str,
    right_csv: str,
    key_cols: list[str],
    conflict_policy: str = "fail",
) -> dict:
    header, base = _parse(base_csv, key_cols)
    _, left = _parse(left_csv, key_cols)
    _, right = _parse(right_csv, key_cols)
    data_cols = [c for c in header if c not in key_cols]

    out_rows = {}
    conflicts = []
    inserted = deleted = updated = 0

    def row_equal(a, b):
        return all(a.get(c) == b.get(c) for c in header)

    def row_modified_from_base(side_rec, base_rec):
        return any(side_rec.get(c) != base_rec.get(c) for c in data_cols)

    all_pks = set(base) | set(left) | set(right)

    def resolve_conflict(pk, cols):
        conflicts.append({"key": tuple(pk), "cols": sorted(cols)})
        return conflict_policy

    for pk in all_pks:
        b = base.get(pk)
        l = left.get(pk)
        r = right.get(pk)

        if b is not None and l is not None and r is not None:
            # All three present.
            if row_equal(l, r):
                if not row_equal(l, b):
                    out_rows[pk] = dict(l)
                    updated += 1
                else:
                    out_rows[pk] = dict(b)
                continue
            # cell-by-cell three-way merge
            merged = dict(b)
            conflict_cols = []
            for c in data_cols:
                bv, lv, rv = b.get(c), l.get(c), r.get(c)
                if lv == rv:
                    merged[c] = lv
                elif lv == bv and rv != bv:
                    merged[c] = rv
                elif rv == bv and lv != bv:
                    merged[c] = lv
                else:
                    conflict_cols.append(c)
            if conflict_cols:
                pol = resolve_conflict(pk, conflict_cols)
                for c in conflict_cols:
                    merged[c] = l.get(c) if pol == "left_wins" else r.get(c)
            out_rows[pk] = merged
            if not conflict_cols and not row_equal(merged, b):
                updated += 1

        elif b is not None and l is None and r is None:
            # both deleted
            deleted += 1

        elif b is not None and (l is None) != (r is None):
            # one side deleted
            survivor = r if l is None else l
            if not row_modified_from_base(survivor, b):
                deleted += 1
            else:
                pol = resolve_conflict(pk, ["__ROW_DELETE__"])
                if (pol == "left_wins" and l is not None) or (pol == "right_wins" and r is not None):
                    out_rows[pk] = dict(survivor)
                # else deletion stands

        elif b is None and l is not None and r is not None:
            # both added
            if row_equal(l, r):
                out_rows[pk] = dict(l)
                inserted += 1
            else:
                diff_cols = [c for c in header if l.get(c) != r.get(c)]
                pol = resolve_conflict(pk, diff_cols)
                out_rows[pk] = dict(l if pol == "left_wins" else r)
                inserted += 1

        elif b is None:
            # single-side add
            rec = l if l is not None else r
            out_rows[pk] = dict(rec)
            inserted += 1

    conflict_count = len(conflicts)
    if conflict_policy == "fail" and conflict_count > 0:
        return {
            "status": "CONFLICT",
            "merged_csv": None,
            "conflicts": conflicts,
            "stats": {
                "inserted": inserted, "deleted": deleted,
                "updated": updated, "conflict_count": conflict_count,
            },
        }

    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(header)
    for pk in sorted(out_rows, key=lambda k: tuple(str(x) for x in k)):
        writer.writerow([out_rows[pk].get(c, "") for c in header])
    return {
        "status": "OK",
        "merged_csv": buf.getvalue(),
        "conflicts": conflicts,
        "stats": {
            "inserted": inserted, "deleted": deleted,
            "updated": updated, "conflict_count": conflict_count,
        },
    }
```

## ENG_08（工程实践）

```python
import copy
import re


class _Resolver:
    def __init__(self, variables, max_depth):
        self.variables = variables
        self.max_depth = max_depth
        self.errors = []
        self.cache = {}
        self.stack = []

    def resolve(self):
        result = {}
        for k in self.variables:
            result[k] = self._value(self.variables[k], depth=0, path=k)
        return result

    def _value(self, v, depth, path):
        if depth > self.max_depth:
            self.errors.append(f"max_depth exceeded at {path}")
            return v
        if isinstance(v, dict):
            return {k: self._value(vv, depth + 1, f"{path}.{k}") for k, vv in v.items()}
        if isinstance(v, list):
            return [self._value(vv, depth + 1, f"{path}.{i}") for i, vv in enumerate(v)]
        if isinstance(v, str):
            return self._string(v, depth, path)
        return copy.deepcopy(v)

    # ---- string interpolation ----
    def _string(self, text, depth, path):
        # Protect escaped \{{ by replacing with a sentinel before scanning.
        sentinel = "\x00ESC_OPEN\x00"
        protected = text.replace("\\{{", sentinel)
        if "{{" not in protected:
            return protected.replace(sentinel, "{{")

        # Whole-string single interpolation? then preserve type.
        m = re.fullmatch(r"\s*\{\{(.*?)\}\}\s*", protected, flags=re.DOTALL)
        if m:
            expr = m.group(1)
            ok, value, _ = self._expr(expr, depth, path)
            if not ok:
                return ""
            if value is None:
                return None
            return copy.deepcopy(value)

        # Mixed / multiple interpolation -> string concatenation.
        out = []
        pos = 0
        while True:
            start = protected.find("{{", pos)
            if start == -1:
                out.append(protected[pos:])
                break
            out.append(protected[pos:start])
            end = protected.find("}}", start + 2)
            if end == -1:
                self.errors.append(f"unclosed interpolation at {path}")
                out.append(protected[start:])
                break
            expr = protected[start + 2:end]
            ok, value, _ = self._expr(expr, depth, path)
            if ok:
                out.append("" if value is None else str(value))
            pos = end + 2
        return "".join(out).replace(sentinel, "{{")

    def _expr(self, expr, depth, path):
        # Split path and filters (filters are separated by top-level '|').
        segments = self._split_filters(expr)
        ref = segments[0].strip()
        filters = segments[1:]
        # Resolve the reference path.
        found, value = self._lookup(ref, depth + 1, path)
        has_default = any(f.strip().startswith("default(") for f in filters)
        if not found:
            if has_default:
                value = None
            else:
                self.errors.append(f"unknown variable path {ref!r} at {path}")
                return False, None, filters
        for f in filters:
            ok, value = self._apply_filter(f.strip(), value, path)
            if not ok:
                return False, value, filters
        return True, value, filters

    def _split_filters(self, expr):
        parts = []
        cur = []
        quote = None
        depth_paren = 0
        for ch in expr:
            if quote:
                cur.append(ch)
                if ch == quote:
                    quote = None
                continue
            if ch in ('"', "'"):
                quote = ch
                cur.append(ch)
            elif ch == "(":
                depth_paren += 1
                cur.append(ch)
            elif ch == ")":
                depth_paren -= 1
                cur.append(ch)
            elif ch == "|" and depth_paren == 0:
                parts.append("".join(cur))
                cur = []
            else:
                cur.append(ch)
        parts.append("".join(cur))
        return parts

    def _lookup(self, ref, depth, path):
        if not ref:
            return False, None
        if ref in self.stack:
            self.errors.append(f"circular reference {ref!r} at {path}")
            return False, None
        if ref in self.cache:
            return True, self.cache[ref]
        parts = ref.split(".")
        cur = self.variables
        for p in parts:
            p = p.strip()
            if not p:
                return False, None
            if isinstance(cur, dict):
                if p not in cur:
                    return False, None
                cur = cur[p]
            elif isinstance(cur, list):
                if not p.isdigit():
                    return False, None
                i = int(p)
                if i < 0 or i >= len(cur):
                    return False, None
                cur = cur[i]
            else:
                return False, None
        # Resolve referenced node recursively (with cycle guard).
        self.stack.append(ref)
        resolved = self._value(cur, depth, path)
        self.stack.pop()
        self.cache[ref] = resolved
        return True, resolved

    def _apply_filter(self, ftext, value, path):
        m = re.match(r"([A-Za-z_]+)\s*(?:\((.*)\))?$", ftext, flags=re.DOTALL)
        if not m:
            self.errors.append(f"invalid filter {ftext!r} at {path}")
            return False, value
        name, arg = m.group(1).strip(), m.group(2)
        if name == "upper":
            return True, str(value).upper()
        if name == "lower":
            return True, str(value).lower()
        if name == "trim":
            return True, str(value).strip()
        if name == "int":
            try:
                return True, int(value)
            except (TypeError, ValueError):
                self.errors.append(f"int filter failed at {path}")
                return False, value
        if name == "quote":
            return True, '"' + str(value).replace('"', '\\"') + '"'
        if name == "join":
            sep = self._filter_arg(arg, "", path)
            if not isinstance(value, list):
                self.errors.append(f"join filter requires list at {path}")
                return False, value
            return True, sep.join(str(x) for x in value)
        if name == "default":
            fallback = self._filter_arg(arg, "", path)
            if value is None or value == "":
                return True, fallback
            return True, value
        self.errors.append(f"unknown filter {name!r} at {path}")
        return False, value

    def _filter_arg(self, arg, default, path):
        if arg is None:
            return default
        a = arg.strip()
        if len(a) >= 2 and a[0] in ('"', "'") and a[-1] == a[0]:
            return a[1:-1]
        return a


def resolve_template_graph(variables: dict[str, object], max_depth: int = 32) -> dict:
    resolver = _Resolver(variables, max_depth)
    resolved = resolver.resolve()
    return {
        "ok": len(resolver.errors) == 0,
        "resolved": resolved,
        "errors": resolver.errors,
    }
```

## ENG_09（工程实践）

```python
import math
import re

_TOK = re.compile(r"[A-Za-z0-9_]+")
NIL = frozenset()  # empty candidate set placeholder handled via ALL set


class _Engine:
    def __init__(self, docs, field_weights, top_k):
        self.N = len(docs)
        self.top_k = top_k
        self.w_title = field_weights.get("title", 1.0) if field_weights else 1.0
        self.w_body = field_weights.get("body", 1.0) if field_weights else 1.0
        self.ids = [d["id"] for d in docs]
        self.all_ids = set(self.ids)
        self.title_toks = {}
        self.body_toks = {}
        self.title_pos = {}
        self.body_pos = {}
        self.dl_title = {}
        self.dl_body = {}
        self.df = {}
        for d in docs:
            did = d["id"]
            tt = [t.lower() for t in _TOK.findall(d.get("title", ""))]
            bt = [t.lower() for t in _TOK.findall(d.get("body", ""))]
            self.title_toks[did] = tt
            self.body_toks[did] = bt
            self.dl_title[did] = len(tt)
            self.dl_body[did] = len(bt)
            tp, bp = {}, {}
            for i, t in enumerate(tt):
                tp.setdefault(t, []).append(i)
            for i, t in enumerate(bt):
                bp.setdefault(t, []).append(i)
            self.title_pos[did] = tp
            self.body_pos[did] = bp
            for t in set(tt) | set(bt):
                self.df[t] = self.df.get(t, 0) + 1
        self.avg_title = (sum(self.dl_title.values()) / self.N) if self.N else 0.0
        self.avg_body = (sum(self.dl_body.values()) / self.N) if self.N else 0.0

    # ---- query lexer ----
    def _lex(self, q):
        tokens = []
        i = 0
        n = len(q)
        while i < n:
            ch = q[i]
            if ch.isspace():
                i += 1
                continue
            if ch == "(":
                tokens.append(("LP", None)); i += 1; continue
            if ch == ")":
                tokens.append(("RP", None)); i += 1; continue
            if ch == '"':
                i += 1
                words = []
                while i < n and q[i] != '"':
                    m = _TOK.match(q, i)
                    if m:
                        words.append(m.group(0).lower())
                        i = m.end()
                    else:
                        i += 1
                if i < n and q[i] == '"':
                    i += 1
                tokens.append(("PHRASE", tuple(words)))
                continue
            m = _TOK.match(q, i)
            if m:
                word = m.group(0)
                i = m.end()
                if word == "AND":
                    tokens.append(("AND", None))
                elif word == "OR":
                    tokens.append(("OR", None))
                elif word == "NOT":
                    tokens.append(("NOT", None))
                else:
                    tokens.append(("TERM", word.lower()))
                continue
            i += 1
        return tokens

    # Recursive descent: OR < AND < NOT < atom, with implicit AND between atoms.
    def _parse(self, tokens):
        self.toks = tokens
        self.pos = 0
        node = self._parse_or()
        return node

    def _peek(self):
        return self.toks[self.pos] if self.pos < len(self.toks) else (None, None)

    def _parse_or(self):
        node = self._parse_and()
        while self._peek()[0] == "OR":
            self.pos += 1
            right = self._parse_and()
            node = ("or", node, right)
        return node

    def _parse_and(self):
        node = self._parse_not()
        while True:
            t = self._peek()[0]
            if t == "AND":
                self.pos += 1
                right = self._parse_not()
                node = ("and", node, right)
            elif t in ("TERM", "PHRASE", "NOT", "LP"):
                right = self._parse_not()
                node = ("and", node, right)
            else:
                break
        return node

    def _parse_not(self):
        if self._peek()[0] == "NOT":
            self.pos += 1
            return ("not", self._parse_not())
        return self._parse_atom()

    def _parse_atom(self):
        t, v = self._peek()
        if t == "LP":
            self.pos += 1
            node = self._parse_or()
            if self._peek()[0] == "RP":
                self.pos += 1
            return node
        if t == "TERM":
            self.pos += 1
            return ("term", v)
        if t == "PHRASE":
            self.pos += 1
            return ("phrase", v)
        self.pos += 1
        return ("empty", None)

    # ---- node evaluation & positive-term collection ----
    def _eval(self, node):
        kind = node[0]
        if kind == "term":
            t = node[1]
            return {d for d in self.ids if t in self.title_pos[d] or t in self.body_pos[d]}
        if kind == "phrase":
            words = node[1]
            if not words:
                return set()
            res = set()
            for d in self.ids:
                if self._phrase_in(words, self.title_pos[d]) or self._phrase_in(words, self.body_pos[d]):
                    res.add(d)
            return res
        if kind == "and":
            return self._eval(node[1]) & self._eval(node[2])
        if kind == "or":
            return self._eval(node[1]) | self._eval(node[2])
        if kind == "not":
            return self.all_ids - self._eval(node[1])
        return set()

    def _phrase_in(self, words, posmap):
        if any(w not in posmap for w in words):
            return False
        first = posmap[words[0]]
        for p in first:
            if all((p + i) in posmap[w] for i, w in enumerate(words)):
                return True
        return False

    def _collect_positive(self, node, negated, out):
        kind = node[0]
        if kind == "term":
            if not negated:
                out.add(node[1])
        elif kind == "phrase":
            if not negated:
                out.update(node[1])
        elif kind == "not":
            self._collect_positive(node[1], not negated, out)
        else:
            self._collect_positive(node[1], negated, out)
            self._collect_positive(node[2], negated, out)

    def _idf(self, t):
        df = self.df.get(t, 0)
        return math.log((self.N - df + 0.5) / (df + 0.5) + 1.0)

    def _score(self, did, qpos):
        k1, b = 1.5, 0.75
        total = 0.0
        for t in qpos:
            idf = self._idf(t)
            # title
            tf = len(self.title_pos[did].get(t, []))
            if tf > 0 and self.avg_title > 0:
                dl = self.dl_title[did]
                total += self.w_title * idf * (tf * (k1 + 1.0)) / (tf + k1 * (1.0 - b + b * dl / self.avg_title))
            # body
            tf = len(self.body_pos[did].get(t, []))
            if tf > 0 and self.avg_body > 0:
                dl = self.dl_body[did]
                total += self.w_body * idf * (tf * (k1 + 1.0)) / (tf + k1 * (1.0 - b + b * dl / self.avg_body))
        return round(total, 6)

    def run(self, query):
        if self.top_k <= 0 or not query.strip():
            return []
        tokens = self._lex(query)
        if not tokens:
            return []
        tree = self._parse(tokens)
        matched = self._eval(tree)
        qpos = set()
        self._collect_positive(tree, False, qpos)
        scored = [{"id": d, "score": self._score(d, qpos)} for d in matched]
        scored.sort(key=lambda x: (-x["score"], x["id"]))
        return scored[:self.top_k]


def build_inverted_query_engine(
    docs: list[dict],
    queries: list[str],
    field_weights: dict[str, float] | None = None,
    top_k: int = 5,
) -> list[list[dict]]:
    engine = _Engine(docs, field_weights or {}, top_k)
    return [engine.run(q) for q in queries]
```

## ENG_10（工程实践）

```python
import struct
import zlib


def _pack_put(lsn, key_b, val_b):
    body = struct.pack(">QBHI", lsn, 1, len(key_b), len(val_b)) + key_b + val_b
    crc = zlib.crc32(body) & 0xFFFFFFFF
    return b"WL" + body + struct.pack(">I", crc)


def compact_wal_segments(
    segments: list[bytes],
    base_snapshot: dict[str, str] | None = None,
) -> dict:
    state = dict(base_snapshot) if base_snapshot else {}
    max_valid_lsn = 0
    valid_records = 0
    truncated = []
    dropped = 0

    for seg_idx, seg in enumerate(segments):
        pos = 0
        n = len(seg)
        bad = False
        while pos < n:
            start = pos
            # Need at least magic(2) + fixed header(15) + crc(4) = 21 bytes.
            if pos + 2 + 15 + 4 > n:
                bad = True
                break
            if seg[pos:pos + 2] != b"WL":
                bad = True
                break
            pos += 2
            lsn, op_type, key_len, val_len = struct.unpack(">QBHI", seg[pos:pos + 15])
            pos += 15
            if lsn == 0 or op_type not in (1, 2) or key_len == 0:
                bad = True
                break
            if op_type == 2 and val_len != 0:
                # Non-standard: we still read val_len bytes if present.
                pass
            total_body = key_len + val_len
            if pos + total_body + 4 > n:
                bad = True
                break
            key_bytes = seg[pos:pos + key_len]
            pos += key_len
            val_bytes = seg[pos:pos + val_len]
            pos += val_len
            stored_crc = struct.unpack(">I", seg[pos:pos + 4])[0]
            pos += 4
            payload = struct.pack(">QBHI", lsn, op_type, key_len, val_len) + key_bytes + val_bytes
            if stored_crc != (zlib.crc32(payload) & 0xFFFFFFFF):
                bad = True
                break
            try:
                key = key_bytes.decode("utf-8")
                val = val_bytes.decode("utf-8")
            except UnicodeDecodeError:
                bad = True
                break
            if op_type == 2 and val_len != 0:
                bad = True
                break
            # Valid frame -> replay with LSN dedup.
            if lsn > max_valid_lsn:
                max_valid_lsn = lsn
                valid_records += 1
                if op_type == 1:
                    state[key] = val
                else:
                    state.pop(key, None)
        if bad:
            truncated.append(seg_idx)
            dropped += n - start

    compacted = bytearray()
    for i, key in enumerate(sorted(state, key=lambda k: k.encode("utf-8")), start=1):
        compacted += _pack_put(i, key.encode("utf-8"), state[key].encode("utf-8"))

    return {
        "state": state,
        "max_valid_lsn": max_valid_lsn,
        "valid_records": valid_records,
        "truncated_segments": truncated,
        "dropped_bytes": dropped,
        "compacted_wal": bytes(compacted),
    }
```
